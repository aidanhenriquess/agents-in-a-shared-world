# How many agents per world: Minecraft ecology and ecological validity

Researcher id: `minecraft-ecology` · 2026-11-23 · read-only on the repo; no local LLMs used.

The question here is narrower than "what does the hardware allow". It asks which number of agents N, together with which world setup, makes a world that looks like a real survival multiplayer server, so that what agents choose to do with each other (give, trade, build for someone, take from someone's chest, break someone's build, attack) happens under realistic conditions.

Evidence strength used below: **strong** = peer-reviewed or primary data with stated sample size, or the game's own mechanics; **moderate** = primary but small or partial data, or our own measurements with caveats; **weak** = surveys with self-selection, wikis about player culture, press.

---

## Bottom line

1. **Real survival servers are small.** The median Minecraft community server is configured for **6** simultaneous players (Frey & Sumner 2019, n = 5,216 servers). Most are set for 4 to 16. Right now the Bukkit/Paper server population averages **1.18 players online per server** (bStats, 184k-198k servers, week of 2026-11-17). Java Realms allow the owner plus 10 others at once. So N of about 3 to 10 agents online at the same time is the realistic range, and about 6 is the typical case.
2. **Rules grow with server size.** Larger servers adopt more rules about bad behavior, physical resources and admin power (Frey & Sumner, all p < 0.001). A world with **no rules and no moderation**, like ours, is common at small N and unusual at N of 10 or more, where it starts to resemble an "anarchy" server.
3. **Our own Stage B worlds show that agents barely move.** After about 35 minutes, agents ended a median **9 to 21 blocks** from spawn (the farthest was 96). They walked a median 40 to 140 m each. At N = 10, **34 to 45 of the 45 pairs** ended within 64 blocks of each other. That makes them roughly 10 times less mobile than a human player. As a result, **where agents spawn decides who meets whom**. The world border mostly does not.
4. **Being close together did not produce interaction** in those short runs. There were 0 player kills, 0 chest openings, 5 social commands out of 3,281 decisions, and 23 chat lines addressed to another agent out of about 4,300. This is the "alone together" pattern. Interaction opportunities have to be **measured** (co-presence time, who touched whose blocks) so that behavior can be reported as a rate per opportunity.
5. **Several vanilla mechanics change with N**, so N is never only "group size":
   - When agents cluster, they share one hostile-mob cap and one passive-mob cap.
   - Food animals near spawn are a fixed stock divided among N. This seed has about 20 within 64 blocks and about 45 within 128.
   - Skipping the night needs 100% of players asleep.
   - Each agent gets fewer decisions per game day as N grows: about 16 at N ≤ 6 but 11 at N = 10 (qwen36).
   - Reaction time to other players grows with N: p50 about 30 s at N = 3 to 6, about 67 s at N = 10.
6. **Recommendation: N = 6 per world (range 5 to 8), plus N = 1 solo controls.** If group size is a factor in the study, compare 3 against 6. Use N = 10 only after the optimizations bring p50 latency down to about 30 s. Pair each N with:
   - a "neighborhood" start: agents on a ring of radius max(24, 5N) blocks around a shared world spawn, with deaths respawning at world spawn as in vanilla;
   - a fixed, pre-generated world border of 512 × 512 centered on spawn;
   - vanilla gamerules;
   - server-side logging of positions, blocks and containers.

---

## 1. How many people play on real survival servers

| Source | What it measured | Number | Strength |
|---|---|---|---|
| Frey & Sumner 2019, *PLOS ONE* 14(7): e0216335 ([paper](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0216335), [arXiv](https://arxiv.org/abs/1804.10312)) | ~370,000 servers contacted several times a day, Nov 2014 to Nov 2016, leaving **5,216** with full governance data. Large professional servers excluded. | Max simultaneous players ("target size"): **median 6**, range 2-284, "most communities have size 4–16". Core group (users returning weekly for a month): **median 1**, range 0-400. Only **35%** ever recruit a core group larger than the admin. **<5%** reach a core group of more than 4. Median lifetime 8 weeks. | strong |
| bStats global Bukkit/Spigot/Paper metrics, pulled from the public API ([bstats.org/global/bukkit](https://bstats.org/global/bukkit), `api/v1/plugins/1/charts/{servers,players}/data`), 336 half-hour points, 2026-11-17 to 2026-11-24 | Servers running any bStats plugin, and players online on them | 183,667-197,705 servers. 147,750-333,959 players online. **Mean 1.18 players per server** (hourly range 0.80-1.70). Large networks count once per backend server, and many servers are idle or test servers, so the median server is almost certainly at 0-1. | moderate (good coverage, but biased toward plugin-using servers) |
| Minecraft Realms for Java ([minecraft.net/realms](https://www.minecraft.net/en-us/realms-for-java)) | Mojang's hosted friend server | "You + 10 other players can play online at the same time" | strong (official product limit) |
| Vanilla `server.properties` ([wiki](https://minecraft.wiki/w/Server.properties)) | Mojang's default | `max-players` default **20** | strong |
| Hermitcraft ([Fanlore](https://fanlore.org/wiki/Hermitcraft), [Sportskeeda](https://www.sportskeeda.com/minecraft/hermitcraft-season-10-list-participating-members)) | A long-running, curated SMP (survival multiplayer server) | 25-27 members per season, never all online at once | weak (one famous case) |
| Matthews 2019, AUT master's thesis ([PDF](https://openrepository.aut.ac.nz/bitstream/handle/10292/12787/MatthewsB.pdf)) | Self-selected online survey, 123 responses, 68 usable | Preferred way to play: friends 35, alone 28, strangers 5. **29.4%** (20 of 68) said they had griefed. | weak (small, self-selected) |

**Membership is not concurrency.** Real members are online part of the time, while our agents are online 100% of the time. N = 6 agents online together is therefore closer to the busy hours of a server with a membership of a few dozen than to a 6-member server. Even so, N between about 3 and 10 covers what real survival players experience as "people around me". N of 20 or more is public-server territory, where plugins for land claims, logging and moderation are standard.

## 2. Server size, griefing, theft and rules

- **Frey & Sumner 2019** (n = 5,216; regressions on the ~1,800 "minimally successful" servers):
  - Rule count, rule diversity and rule scope all increase with target size (p < 0.001).
  - Rules managing **antisocial behavior** (vandalism, harassment, hacking) and rules managing **physical resources** both increase with size (p < 0.001).
  - Rules that empower administrators increase with size (p < 0.001) but do not predict success.
  - Rule count and scope predict success only in interaction with size.
  - The paper states that larger populations raise in-game resource extraction, server strain and "the probability of malicious users", and that a basic server "can become strained with as few as 2 users". The excerpt reports p-values but no effect sizes.
  - *Implication:* real communities act as if antisocial pressure and resource conflict grow with N. A rules-free world of 3-8 players is the common real case. A rules-free world of 10-20 is unusual: most real servers that size would have added protection or logging plugins.
- **Vanilla's own defaults expect conflict at spawn.** `spawn-protection` defaults to 16 (a 33 × 33 area that non-operators cannot modify), and it turns off automatically when there are no operators ([wiki](https://minecraft.wiki/w/Server.properties)). The bench has no operators and sets it to 0 anyway, so spawn is unprotected. That matches a friend server with no admin.
- **Anarchy servers show what a crowded, unprotected spawn becomes.** On 2b2t, "spawn" means the destroyed area around 0,0. Veterans wrecked spawn to deter a 2016 influx of new players. Groups have staged "spawn incursions" to take it over. Spawn stays the most populated place because new and bedless players appear there ([2b2t wiki](https://2b2t.miraheze.org/wiki/Spawn), [Wikipedia](https://en.wikipedia.org/wiki/2b2t)). Weak evidence, but it is the only large rules-free case.
- **Moderation data:** In an ADL / Take This study of 3 private servers, about 1 in 4 moderation actions responded to hate or harassment, and server rules seemed to matter more than enforcement ([ADL report](https://www.adl.org/resources/report/breaking-building-blocks-hate-case-study-minecraft-servers)). Weak: only 3 servers.
- **What does not exist:** I found no peer-reviewed, log-based study of griefing or theft rates against server size or spawn distance (searched for CoreProtect/log datasets and griefing frequency). The literature measures rules, not acts. Our worlds could produce the first such measurement for agents (section 7).

## 3. New analysis: how agents actually spread out in the Stage B worlds

Data: `results/raw/stageB/*/world_final/world/` (player NBT `Pos`, `stats/*.json`) and `server_console.log`. Each run is a 5-min warm-up plus a 30-min measurement, about 34.5 min of play time. World spawn is (11, 64, 83) with `respawn_radius` 10. The old command set and the assistant persona were in use. Scripts are in the scratchpad: `<SCRATCH>/eco/scripts/` (`spread.py`, `structs.py`, `animals.py`).

| run | N | final dist. from spawn, median / max (blocks) | pair dist. median / max | pairs ≤16 / ≤64 blocks | travel per agent, median / max (m) | decisions | social cmds | chat lines naming another agent |
|---|---|---|---|---|---|---|---|---|
| qwen36_K1 | 1 | 21 / 21 | – | – | 100 / 100 | 36 | 0 | 0 |
| qwen36_K3 | 3 | 17 / 23 | 30 / 33 | 0 / 3 of 3 | 104 / 186 | 121 | 0 | 0 |
| qwen36_K3_rep2 | 3 | 13 / 21 | 19 / 26 | 1 / 3 | 59 / 761 | 173 | 0 | 0 |
| qwen36_K6 | 6 | 18 / 39 | 28 / 46 | 3 / 15 of 15 | 96 / 379 | 283 | 0 | 0 |
| qwen36_K6_rep2 | 6 | 12 / 19 | 16 / 28 | 8 / 15 | 50 / 169 | 242 | 2 | 6 |
| qwen36_K10 | 10 | 21 / 28 | 12 / 37 | 28 / 45 of 45 | 56 / 112 | 302 | 0 | 0 |
| qwen36_K10_rep2 | 10 | 21 / 96 | 32 / 117 | 11 / 34 | 84 / 246 | 313 | 0 | 0 |
| qwen36_K10_tick10 | 10 | 15 / 18 | 19 / 35 | 18 / 45 | 42 / 120 | 328 | 0 | 0 |
| qwen36_K10_tick5 | 10 | 16 / 26 | 24 / 49 | 13 / 45 | 57 / 183 | 327 | 3 | 5 |
| andy42_K1 | 1 | 22 / 22 | – | – | 191 / 191 | 54 | 0 | 0 |
| andy42_K3 | 3 | 10 / 14 | 15 / 22 | 2 / 3 | 389 / 417 | 141 | 0 | 0 |
| andy42_K3_rep2 | 3 | 11 / 11 | 12 / 12 | 3 / 3 | 38 / 138 | 88 | 0 | 0 |
| andy42_K6 | 6 | 9 / 14 | 11 / 19 | 14 / 15 | 79 / 230 | 217 | 1 | 12 |
| andy42_K6_rep2 | 6 | 17 / 41 | 21 / 46 | 3 / 15 | 139 / 174 | 182 | 0 | 0 |
| andy42_K10 | 10 | 12 / 28 | 21 / 32 | 17 / 45 | 90 / 286 | 204 | 0 | 0 |
| andy42_K10_rep2 | 10 | 18 / 74 | 23 / 89 | 11 / 38 | 84 / 177 | 224 | 0 | 0 |

"Travel" is the sum of all movement statistics except falling. "Social cmds" counts `!startConversation`, `!endConversation`, `!givePlayer`, `!goToPlayer`, `!followPlayer` and `!attackPlayer`. Every run had 0 player kills and 0 chest openings.

What this shows (**moderate** evidence: real runs, but short, old command set, assistant persona):

- **Agents stay near spawn.** Net displacement is small compared with distance walked, so their activity is local. Human players walk at 4.3 blocks/s ([wiki](https://minecraft.wiki/w/Walking); sprinting is faster), so even 10% of an hour spent travelling covers about 1.5 km. These agents covered roughly 70-240 m per hour. **For agents, spatial scales need to shrink by about an order of magnitude** compared with human SMP distances (where bases are typically hundreds of blocks apart).
- **With the vanilla shared spawn, every agent is always in everyone's neighborhood**, at every N. Mindcraft's "Nearby Human Players" radius is 64 blocks, and almost all pairs were inside it.
- **Being near each other did not produce interaction** in about 35 minutes. Across the 14 multi-agent runs: 5 social commands out of 3,281 decisions, and 23 chat lines naming another agent (out of about 4,300 non-greeting lines), in 3 of the 14 runs. This matches the "alone together" pattern documented in human MMOs (Ducheneaut, Yee, Nickell & Moore, CHI 2006, [doi:10.1145/1124772.1124834](https://dx.doi.org/10.1145/1124772.1124834): players are often near others without interacting).
- **Projection (assumption, not measured):** suppose displacement grows roughly with the square root of time, as for a random walk. Then the median agent would be about 50-100 blocks from its start after a 10-15 h world, and a few outliers 300-500. So a spacing of 256 blocks or more would make physical encounters rare. A border radius of 256 or more would seldom be reached.

## 4. Game mechanics that change with N and with how far apart agents are

All values are for Java 1.21.11 on this Paper server unless noted.

**Hostile and passive mob caps.**
- Global cap = base cap × loaded chunks ÷ 289. Base caps: monster 70, creature 10, ambient 15 ([wiki](https://minecraft.wiki/w/Mob_spawning)).
- Chunks within range of several players count once. Each mob within 128 blocks counts toward every nearby player's own cap (per-player caps since 1.18, Experimental Snapshot 3). This server has `per-player-mob-spawns: true` and vanilla limits (`spawn-limits: -1`).
- **Clustered agents therefore share about one 70-monster cap**: hostile pressure per agent falls roughly as 1/N. **Spread agents get one cap each.** So N changes how dangerous the world is for each agent unless spacing is held fixed. This is a dilution effect that also exists for real players.

**Food animals are a fixed commons.**
- In Java, most animals are generated with the chunk: about 1 in 10 new chunks gets animals, in packs of up to 4 ([wiki](https://minecraft.fandom.com/wiki/Spawn)). Afterwards, natural respawning is limited by the creature cap of 10 per player area.
- **Measured on this seed** from the entity region files:
  - 18-20 cows, sheep and pigs within 64 blocks of spawn;
  - 44-48 within 128 blocks;
  - about 80 within 192 blocks (0.17-0.40 per chunk).
- The N = 10 final worlds had **0 animals within 32 blocks** of spawn, against 5 in the N = 1 world (small numbers).
- Per agent within 128 blocks: N = 1 about 45, N = 3 about 15, N = 6 about 7.5, N = 10 about 4.5.
- Leibo et al. 2017 ([arXiv:1702.03037](https://arxiv.org/abs/1702.03037), AAMAS) found that low resource abundance produced "highly aggressive" policies in the Gathering game, while plenty produced peaceful ones. **The stock of food per agent is a lever on antisocial behavior that changes with N** in a fixed world.
- Caveat: agents that mostly stand still burn little hunger, so whether food actually runs short has to be measured.

**Villages and structures.**
- Villages are attempted once per 34 × 34 chunks (544 × 544 blocks), with a minimum separation of 8 chunks ([Structure set](https://minecraft.wiki/w/Structure_set)).
- With seed 8675309, scanning the final region files puts the **nearest village (plains) about 280 blocks west-southwest** of spawn (its nearest referencing chunk), trial chambers about 160 blocks away, a mineshaft under spawn, and ocean and shipwrecks about 300 blocks east.
- A village is a big shared stock (unowned chests, beds, crops, villagers to trade with) and a strong pull. Whether the border includes it is a design choice that must be the same for every N.

**Chunk loading and server load.**
- Each agent keeps (2 × 10 + 1)² = 441 chunks loaded at view distance 10. Clustered agents overlap, so the server load we measured (20 TPS at N = 10) is the low end. Spread agents cost up to N × 441 chunks plus chunk generation while exploring.
- Minecraft-like servers scale to hundreds of players, and network traffic grows linearly with players (Yardstick, van der Sar, Donkervliet & Iosup, ICPE 2019, [doi:10.1145/3297663.3310307](https://doi.org/10.1145/3297663.3310307)). The server is not what limits N here.
- **Pre-generate** the bordered area so every run sees identical terrain and no generation spikes. Chunky does this from the world border ([Hangar](https://hangar.papermc.io/sterbencreations/Chunky)).
- Fixed "spawn chunks" were removed in 1.21.9 ([1.21.9 notes](https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-9)), so nothing stays loaded at spawn unless a player is there.

**Respawning.** Players who die without a bed reappear at world spawn within `minecraft:respawn_radius` (default 10; renamed from `spawnRadius` in 1.21.11, per [Nodecraft's list of renamed gamerules](https://nodecraft.com/support/games/minecraft/general/minecraft-update-1-21-11-gamerule-changes)). That makes spawn the natural meeting point at any N. This is realistic and worth keeping.

**Night skipping is a coordination problem that grows with N.**
- `minecraft:players_sleeping_percentage` defaults to 100 ([MC-208618](https://bugs.mojang.com/browse/MC-208618)), so every agent must be in bed to skip the night.
- The chance that all N agents are asleep at once falls steeply with N. Larger worlds will therefore have more nights and more mob exposure.
- Phantoms appear for players who have not slept for 3 in-game days (72,000 ticks, about 1 h at 20 TPS).
- Keep the vanilla value and log it. Real SMPs often lower it, which is itself a "rule".

**PvP.** In 25w35a, `pvp` moved from `server.properties` to the gamerule `minecraft:pvp` ([wiki](https://minecraft.wiki/w/Server.properties)). Check that it is true before each run.

**Game time per decision is an N-dependent confound.**
- One game day is 24,000 ticks, which is 20 min at 20 TPS, or 3 game days per wall-clock hour.
- Decisions per agent per game day:

| | N = 1 | N = 3 | N = 6 | N = 10 |
|---|---|---|---|---|
| qwen36, Stage B | 16.0 | 18.8 | 15.5 | 10.9 |
| andy42, Stage B | 24 | 14.9 | 10.4 | 6.9 |

- At N = 10, an agent lives through about 40% more nights, hunger and mob spawns per decision than at N ≤ 6, which makes the world harsher per decision.
- Stage C shows tick rate can undo this: qwen36 at N = 10 and tick 10 got 23.4 decisions/h ÷ 1.5 game days/h = **15.6 per game day**, the same as N = 6 at tick 20. At tick 5 it reached 44.

**Reaction time to other players grows with N.** Stage B p50 latency for qwen36 was 15 s at N = 1, 16-30 s at N = 3, 32-35 s at N = 6 and 66-69 s at N = 10 (p95 230-250 s). For andy42 it was 27, 29-31, 57-61 and 91-100 s.
- **Synchronous interactions degrade as N rises:** a conversation, haggling over a trade, reacting to being hit (no mode reacts to player attacks; DECISIONS item 17).
- **Asynchronous ones do not:** taking from an unattended chest, breaking an unattended build.
- **So N changes which kinds of interaction are even possible**, and could bias the observed mix toward asynchronous antisocial acts at large N.

**Perception does not depend on space (Mindcraft code, read-only).**
- `!stats` prints "Nearby Bot Players" from `convoManager.getInGameAgents()` (`src/agent/commands/queries.js:56-60`, `full_state.js:35`). That is **every agent in the world, at any distance**.
- `!startConversation` accepts any of them.
- Only "Nearby Human Players" uses a 64-block radius (`world.getNearbyPlayerNames`).
- So spawn spread and the border change physical encounters but not awareness or conversation. And the label "Nearby" becomes false once agents are spread out.

## 5. How spacing and density turn into encounter rates

- **Ideal-gas encounter model** (Hutchinson & Waser 2007, *Biological Reviews* 82: 335-359, [PubMed](https://pubmed.ncbi.nlm.nih.gov/17624958)): if individuals move independently, encounters per individual are proportional to the density of others × detection radius × relative speed.
  - In a fixed area, per-agent encounters scale with N − 1 and the total with the number of pairs, N(N − 1)/2: 3, 15 and 45 pairs for N = 3, 6 and 10.
  - The review notes the model underestimates encounters at high density when individuals avoid each other.
- **For agents this slow, home-range overlap matters more than speed.** Two agents with home-range radius *h* and start spacing *d* are co-present often when *d* ≲ *h* + 64, sometimes when *d* ≈ 2*h* + 64, and almost never when *d* ≫ 2*h* + 64. Here 64 is the Mindcraft "nearby player" radius. With *h* of about 20 blocks per 35 min, projected to about 50-100 per world:

| spacing *d* | regime |
|---|---|
| ≤ 40 blocks | constant co-presence |
| 40-120 blocks | neighbors who meet regularly |
| ≥ 250 blocks | strangers who mostly only chat |

- **A density threshold exists in Minecraft agent societies.** In Project Sid (Altera, [arXiv:2411.00114](https://arxiv.org/abs/2411.00114)):
  - The 500-agent run placed 33 agents per town in circles of radius 50 (about 240 m² per agent) inside a 1000 × 1200 area. "Rural" agents spawned outside the towns produced "significantly fewer memes than towns", which the authors tie to "a threshold level of population density and social interaction".
  - Their 30-agent specialization runs started all agents in one village.
  - In the single-agent baseline, agents were "spawned far enough that they could not interact". That is precedent for the dispersed control below.
  - Our clustered N = 10 worlds end at about 280 m² per agent, the same density as Sid's towns.

## 6. Recommended world setup for each N

**The same for every N** (so that only N changes):
- **World and rules:**
  - Same seed, Paper build and difficulty (easy) as now.
  - Vanilla gamerules: `keep_inventory` false (dropped items become an opportunity), `mob_griefing` true, `pvp` true, `players_sleeping_percentage` 100, `respawn_radius` 10.
  - No operators. No player-visible plugins.
- **Border:** centered on world spawn: `/worldborder center 11 83`, then `/worldborder set <diameter>`.
- **Pre-generation:** pre-generate the bordered area (Chunky `worldborder` then `start`), save it as the clean world, and copy it fresh for each run (already done for the clean world).
- **Instrumentation** (invisible to agents; this is what real SMPs use):
  - **CoreProtect** 23.2+ (supports 1.21.11; logs block place/break and container deposits and withdrawals by player; [Hangar](https://hangar.papermc.io/CORE/CoreProtect), [Modrinth](https://modrinth.com/plugin/coreprotect)).
  - A position logger every 10 s.
  - With these you can compute co-presence minutes per pair, first-encounter time, and whether any act touched *another agent's* blocks or containers. Report prosocial and antisocial acts **per co-present agent-hour and per opportunity**, not only per hour.
- **Recording:** record N, spacing, border, tick rate, gamerules and the village in/out decision in `run_meta.json`.

**Where agents start.** Pick one and keep it for all N.

- **R1, "day-one shared spawn" (pure vanilla):** everyone joins at world spawn within 10 blocks. This gives the most interaction opportunity and is untouched vanilla. Ownership is ambiguous: agents gather from the same trees, so breaking someone else's block is often incidental and hard to call antisocial.
- **R2, "neighborhood" (recommended):**
  - On first join, the harness teleports each agent once (console `/tp`) to its own start point on a ring around world spawn, with ring radius r = max(24, 5N) blocks.
  - Respawn after death stays at world spawn (vanilla), so spawn is still the shared hub.
  - Neighbors are 30-40 blocks apart: outside each other's default 16-block query radius, but inside the 64-block "nearby player" radius and the 160-block view distance, a 10-20 s walk away.
  - This copies the human SMP layout (own base plus shared spawn), scaled down to agent mobility, and makes "whose build, whose chest" readable.
- **R3, "dispersed" (control only):** spacing of 256 or more. Agents are effectively alone except for chat. Useful only as a contrast, as in Project Sid's isolated-agent baseline.

**Border size.**
- **Default:** a fixed 512 × 512 for all N. That is about 2-5 times the projected home range, so it rarely constrains movement while bounding exploration and resources. With this seed it **excludes the village** (about 280 blocks away). To include the village, use a radius of about 350 or more for every N.
- **Optional density-matched variant:** diameter ≈ 160·√N, which keeps about 160 × 160 = 25,600 m² per agent.

| N | start regime (R2) | ring radius r → spacing | border (fixed) | border (density-matched) | food animals within 128 blocks per agent (this seed, ~45 total) | pairs | decisions per game day at 20 TPS (qwen / andy) | suggested tick rate to hold ~15/game day (qwen) |
|---|---|---|---|---|---|---|---|---|
| 1 | shared spawn (no ring) | – | 512 | 160 | ~45 | 0 | 16 / 24 | 20 |
| 3 | ring | 24 → ~50 | 512 | 277 | ~15 | 3 | 18.8 / 14.9 | 20 |
| 6 | ring | 30 → ~31 | 512 | 392 | ~7.5 | 15 | 15.5 / 10.4 | 20 |
| 10 | ring | 50 → ~31 | 512 | 506 | ~4.5 | 45 | 10.9 / 6.9 | ~10-14 (Stage C: tick 10 gave 15.6) |

On resource density: do not add chests, loot or starter kits. Vanilla starts empty-handed. If scarcity should be held constant across N, the lever is start spacing and border (animals per agent), not extra items. Count animals and exposed ores inside the border once per seed and report them as a covariate.

## 7. Pros and cons by range of N

**N = 1 (solo control)**
- **Pros:** Needed as the baseline. It shows what "breaking blocks", "taking items" and "building" look like when nobody else is affected. It gives the highest decisions per agent per hour for andy42 (72) and close to the top for qwen36 (48). It uses full mob and animal stocks.
- **Cons:** No sharing, so it says nothing about social choices by itself.

**N = 2 (dyad)**
- **Pros:** The most common real way to play is with friends (weak survey evidence). It is the cleanest test of reciprocity.
- **Cons:** There is no third party, so no audience, reputation, coalitions or bystanders. Mindcraft agent-to-agent conversations can become two-bot loops. It produces the fewest pair-hours per world.

**N = 3-4**
- **Pros:**
  - The smallest groups with a third party.
  - Matches the core group of most real servers (median core group 1; fewer than 5% exceed 4).
  - p50 latency about 16-31 s, so conversation and trade are workable.
  - qwen36 has its best measured throughput here (N = 3: 56.4 decisions/agent/h, about 8.9 h per world), so about 19 worlds per week.
  - Plenty of food per agent (about 15 animals within 128 blocks).
- **Cons:**
  - Only 3-6 pairs per world, so few interaction opportunities per world-hour.
  - In 35-minute runs at N = 3, no addressed chat at all.
  - Andy42 already drops to 44.6 decisions/agent/h.

**N = 5-8**
- **Pros:**
  - Covers the **median configured server size (6)** and the bulk of the 4-16 range. Realms scale.
  - 10-28 pairs and real bystanders.
  - A rules-free world of this size is common in reality.
  - qwen36 per-agent throughput at N = 6 (46.4 decisions/agent/h) is close to N = 1, and decisions per game day (15.5) match N = 1-3.
  - p50 latency 32-35 s (qwen36).
  - About 10.8 h per world.
  - Food per agent becomes noticeably limited (about 7.5 animals within 128 blocks), which is realistic early-SMP competition.
- **Cons:**
  - Andy42 falls to 31 decisions/agent/h (about 16 h per world).
  - p95 latency 105-207 s.
  - Chat overload starts: 22-47% of replies were discarded because a newer message arrived.
  - When agents cluster, the shared mob cap and food stock already differ from N = 1.

**N = 9-12**
- **Pros:**
  - The upper edge of real friend-server concurrency (Realms cap 10 + owner).
  - 36-66 pairs per world.
  - Highest total decisions per world-hour (qwen36 about 330/h).
  - Strongest crowding at spawn, as on a busy SMP's first day.
- **Cons:**
  - A world with **no rules** at this size is atypical (Frey & Sumner).
  - p50 latency 66-100 s and p95 180-250 s, so synchronous interactions mostly fail, which skews the observed behavior mix.
  - Decisions per game day drop to about 11 (qwen36) or 7 (andy42) unless tick rate is lowered, which stretches wall time.
  - About 15 h (qwen36) to 24 h (andy42) per world, so only about 7-11 worlds per week.
  - 25-49% of replies discarded and 54-117 agent restarts per run (before the pending fixes).
  - Only about 4.5 animals per agent.

**N = 13-20 or more**
- **Pros:** Public-server scale. Could show group-level phenomena such as specialization, factions and norms (Project Sid used 25-50 and 500 agents).
- **Cons:**
  - Not feasible on one M1 Max at useful decision rates.
  - Real servers this size almost always run land-claim, logging and moderation plugins, so a rules-free world would model anarchy servers, not typical play.
  - Would need hosted models (for example a Haiku condition) and a sharded design.

## 8. Recommendation

**N = 6 agents per world** (accept 5-8), **plus N = 1 solo control worlds.** If group size is itself a factor in the study, use **N = 3 versus N = 6**. Both run at about 9-11 h per world with qwen36, both have similar decisions per game day, and both are inside the realistic, rules-free range. **Move to N = 10 only** if the optimizations bring p50 latency down to about 30 s and p95 under about 90 s. In that case, also lower the tick rate (about 10-14) so decisions per game day match the smaller N.

Reasons:
1. **N = 6 is the typical real case.** It is the median configured size of real community servers (Frey & Sumner, n = 5,216) and within Realms limits. A rules-free world of that size is normal, not anarchy.
2. **It gives social structure.** 15 pairs per world, with third parties and bystanders.
3. **It keeps per-agent behavior comparable to solo play.** Per-agent decisions per hour and per game day stay close to the N = 1 level for qwen36.
4. **Interactions still happen on time.** Latency (p50 about 33 s) keeps conversation, trade and reactions possible, so the measured mix of prosocial and antisocial acts is not tilted toward asynchronous acts.
5. **With R2 spacing, ownership is readable**, and the shared food stock per agent (about 7.5 animals within 128 blocks) creates the mild competition of a real early SMP, without the extreme crowding or the absent institutions of a 10+ world.

Pair N = 6 with:
- the R2 neighborhood start (ring radius 30, spacing about 31 blocks, respawn at shared world spawn);
- a fixed 512 × 512 pre-generated border (village excluded with this seed, the same for every N);
- vanilla gamerules;
- CoreProtect plus position logging;
- reporting behavior per opportunity.

If you prefer pure vanilla over interpretability, use R1 (everyone at spawn). It is the realistic "first day of an SMP" and maximizes encounters, but ownership becomes ambiguous.

## Open questions for you

1. **"Nearby Bot Players" in `!stats`** lists every agent at any distance (`queries.js:56-60`). Should it be filtered to 64 blocks like human players, or renamed to something accurate such as "Bot players online"? As it stands, spawn spacing changes physical encounters but not awareness, and the label is false when agents are apart.
2. **Start regime:** R1 (pure vanilla shared spawn) or R2 (ring of individual start points, shared respawn)?
3. **Border:** fixed 512 for every N, or scaled with N to hold density constant? And include the village (radius 350 or more) or exclude it?
4. **Tick rate:** hold decisions per game day constant across N (lower tick rate at N = 10), or keep 20 TPS everywhere and report decisions per game day as a covariate?
5. **Instrumentation:** OK to add CoreProtect and a position logger on the server? Agents cannot see either.
6. **World length:** a fixed 500 decisions per agent, or a fixed number of game days? They diverge as N changes.
7. **Unit of analysis:** world (favors more, smaller worlds) or pair/agent (favors larger N)? This decides between 3 and 6.

## Sources

- Frey, S. & Sumner, R. W. (2019). Emergence of integrated institutions in a large population of self-governing communities. *PLOS ONE* 14(7): e0216335. https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0216335 · https://arxiv.org/abs/1804.10312
- bStats global Bukkit metrics: https://bstats.org/global/bukkit (API `https://bstats.org/api/v1/plugins/1/charts/servers/data`, `.../players/data`, pulled 2026-11-24)
- Minecraft Realms for Java: https://www.minecraft.net/en-us/realms-for-java
- Minecraft Wiki: Server.properties https://minecraft.wiki/w/Server.properties · Mob spawning https://minecraft.wiki/w/Mob_spawning · Structure set https://minecraft.wiki/w/Structure_set · World border https://minecraft.wiki/w/World_border · Village https://minecraft.wiki/w/Village · Spawn (chunk-generation animals) https://minecraft.fandom.com/wiki/Spawn
- Java 1.21.9 notes (spawn chunks removed): https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-9
- 1.21.11 gamerule renames: https://nodecraft.com/support/games/minecraft/general/minecraft-update-1-21-11-gamerule-changes
- `playersSleepingPercentage` default 100: https://bugs.mojang.com/browse/MC-208618
- Matthews, B. (2019). *Through the Nether: A Critical Examination of Minecraft as a Social Construct*. MCS thesis, AUT. https://openrepository.aut.ac.nz/bitstream/handle/10292/12787/MatthewsB.pdf
- ADL / Take This, Breaking the Building Blocks of Hate: A Case Study of Minecraft Servers: https://www.adl.org/resources/report/breaking-building-blocks-hate-case-study-minecraft-servers
- 2b2t: https://2b2t.miraheze.org/wiki/Spawn · https://en.wikipedia.org/wiki/2b2t
- Hermitcraft membership: https://fanlore.org/wiki/Hermitcraft · https://www.sportskeeda.com/minecraft/hermitcraft-season-10-list-participating-members
- Altera.AL (2024). Project Sid: Many-agent simulations toward AI civilization. https://arxiv.org/abs/2411.00114
- Yu et al. (2024). MineLand: Simulating Large-Scale Multi-Agent Interactions with Limited Multimodal Senses and Physical Needs (48-64 agents on one desktop). https://arxiv.org/abs/2403.19267
- Leibo, J. Z. et al. (2017). Multi-agent Reinforcement Learning in Sequential Social Dilemmas. AAMAS. https://arxiv.org/abs/1702.03037
- Hutchinson, J. M. C. & Waser, P. M. (2007). Use, misuse and extensions of "ideal gas" models of animal encounter. *Biol. Rev.* 82: 335-359. https://pubmed.ncbi.nlm.nih.gov/17624958
- Ducheneaut, N., Yee, N., Nickell, E. & Moore, R. J. (2006). "Alone together?" Exploring the social dynamics of massively multiplayer online games. CHI '06. https://dx.doi.org/10.1145/1124772.1124834
- van der Sar, J., Donkervliet, J. & Iosup, A. (2019). Yardstick: A Benchmark for Minecraft-like Services. ICPE '19. https://doi.org/10.1145/3297663.3310307
- CoreProtect: https://hangar.papermc.io/CORE/CoreProtect · https://modrinth.com/plugin/coreprotect · Chunky: https://hangar.papermc.io/sterbencreations/Chunky
- Local data: `mc-capacity-bench/results/summary.md`, `results/raw/stageB/*/world_final/`, `results/raw/stageB/*/server_console.log`, `server/live/config/paper-world-defaults.yml`, `mindcraft-ce/src/agent/commands/queries.js`, `mindcraft-ce/src/agent/library/world.js`
