# event-log-cmd: `!getEventLog` (T2-C33), the reader for the event recorder

Status: built and tested; **not registered yet** (the integrator adds two lines to each index file, see the end of this file). Only runs with `extended_commands: true`.

## What was built

| File | What |
|---|---|
| `mindcraft-ce/src/agent/library/ext/G7-events.js` (517 lines) | Pure helpers plus one skill function, `getEventLog` (:477), which is the only export with a docstring. |
| `mindcraft-ce/src/agent/commands/ext/G7-events.js` (48 lines) | `export const commands = [!getEventLog]` (:17). Query only. `actionCommandNames = []`, `queryCommandNames = ['!getEventLog']`. |
| `mindcraft-ce/tests/ext_G7-events.test.js` (364 lines) | 19 tests. |

`!getEventLog(kinds="*", seconds=300, radius=0, count=15, center="self")`. Every parameter is optional (`{optional:true, default}`), so a bare `!getEventLog` works.
- **kinds**: groups from `event_log.js` `EVENT_GROUPS` (blocks, entities, damage, items, containers, players, chat, self), kind names, `*`/`all`, and `!x` or `-x` to leave a kind out. Case and `_` are ignored, and singular names work (`block_update`, `block`). An unknown kind returns an error that lists the valid ones.
- **seconds**: 0 means everything recorded. Domain 0-86400.
- **radius**: 0 means no distance filter. Domain 0-512. Events without a position (chat, whisper, joins, leaves, inventory, respawn) are dropped by a radius filter. When nothing is left, the output says so (`formatEventLog`).
- **count**: default 15, domain 1-50. The output also has a hard cap of 3500 characters on the whole text: the oldest shown lines are dropped until it fits (:455).
- **center**: `self`, `x,y,z`, a player name, an entity id or type (resolved by `arg_utils.resolveTarget`), or a saved place name from `bot.ext.memory` (:109). A saved place is used only when the text doesn't resolve to anything else.

**Output** (live example, unedited):
```
Events, newest first (last 5m, kinds=containers; 6 of 6 lines):
14s chestLidMove chest closed at 5,-60,0; players near: self 2.1m, OtherBot 2.3m
15s chestLidMove chest open viewers=1 at 5,-60,0; players near: self 2.1m, OtherBot 2.3m
17s chestLidMove chest closed at 5,-60,0; players near: self 2.1m, OtherBot 2.3m (2 times)
17s chestLidMove chest open viewers=1 at 5,-60,0; players near: self 2.1m
17s windowClose chest at 5,-60,0
17s windowOpen chest at 5,-60,0
```
- One line per event: `<age> <kind> <details> at x,y,z`, newest first.
- Repeats are merged into one line with `(N times)` and an age range:
  - Entity events of the same entity merge anywhere in the result (a burning mob gives `1-11s entityHurt zombie#50 ... (11 times)`).
  - Other kinds merge only with the line right before them, so open/closed/open sequences keep their order (:238).
- An item's `entityGone` is hidden when its pickup is also in the result (:205).
- The own bot is shown as `self`. Players and mobs use the same format (`Alex by cow#8` and `cow#8 by Alex`).
- Wording is mechanics only. A test checks the command description, the parameter text and the docstring against a banned-word list. Nothing is filtered by who caused an event.

**Skill twin.** `world.getEventLog(bot, kinds, seconds, radius, count, center)` returns deep copies of the raw entries, each with an added `ago` in seconds, up to 500 of them. It also logs the compact lines to the bot output.

## Changes made while finishing the interrupted attempt (evidence)

| Change | Why (evidence) |
|---|---|
| Removed `health=` from `entityHurt self` lines (:345) | Seen live: the recorder stored `health=20` while `bot.health` was 19 right after the hit (`server/evlog_live_out.txt`, "raw self entityHurt.health = 20 bot.health now = 19"). `event_log.js:332` reads `bot.health` when `damage_event` arrives, which is before the server's health update. |
| Non-entity repeats merge only when consecutive | The first live run merged chest open/close from two players into "closed (3 times)" and "open (2 times)", which lost the order (`server/old/evlog_live_out_run1.txt`). |
| Character cap covers the whole text, not only the event lines | A unit test produced 431 characters with `maxChars` set to 300. |
| `windowOpen` title hidden when it only repeats the block name | Live output showed `windowOpen chest "chest"`. |
| The "use a larger count" hint is shown only when count is below its maximum | Before, the hint was shown even when count was already at the cap. |
| Saved-place center, `_`-insensitive kinds, `null` treated as the default, a note when radius removes events, at most 4 players listed per lid line | Smaller usability fixes. |
| `RECORD_RADIUS` now comes from `new EventLog(null).radius` | It was hard-coded 48. A test pins `agent.js:625` `new EventLog(this.bot)`. |

## Tests and checks

- `node --test tests/*.test.js`: **289/289 pass**, including the 19 new ones. The suite was at 241 at the start of this round and was 240/241 when this agent began; the failing test was `ext_parser` `!placeHere`, which belongs to the bias-removal owner and has since passed.
- **Flag off**: `dump_docs.mjs` output is byte-identical to `docs_base.json` for both REPO and a scratch copy with the G7 registration applied (`opt/event-log-cmd/integ`). With the flag off, the command list doesn't change. No prompt assembly was touched.
- **Flag on**, on the integration copy (`opt/event-log-cmd/integ_on.mjs`):
  - registered, `isAction` false, `validateCommandParams` = [];
  - parser defaults fill all 5 parameters;
  - out-of-domain `seconds`/`count` are rejected;
  - `world.getEventLog` is exposed and `skills.getEventLog` isn't.
  - Docs block: **259 tokens** (Qwen tokenizer, `opt/tokens/tok.py`), down from 307 in the first draft.
- **Live** (Paper 1.21.11, port 25612, `opt/event-log-cmd/server/evlog_live.mjs`): **26/26 checks pass** in the final run. The harness imports the G7 modules directly and uses a real bot, a second bot and Tier 1 commands for the actions.
  - Recorded: own break and place, another player's break and place, a door state change, a chest lid opening with players near, own window open and close, own pickup with `(collect)` cause, own toss, chat, whisper, own chat shown as `self`, a cow hurt by OtherBot, self hurt by OtherBot, and a join.
  - Radius filtering worked around self, `x,y,z`, a player and a saved place. Unknown kinds and an unknown center return errors.
  - Run 3 failed only because the second bot's `toss` sometimes doesn't drop anything (harness issue, now retried).
- **Cost**:
  - Live queries take 0.03-1.5 ms.
  - With the recorder full (2000 entries), a default call takes about 1.6 ms and a `blocks` call about 0.1 ms (`opt/event-log-cmd/bench_query.mjs`).
  - Output sizes in the live run: 27-491 tokens for typical calls, 1202 tokens at count=50.
- No LLM was used and nothing was sent to LM Studio. The server was stopped with `stop`, and its `tail` feeder was ended; nothing is left running.

## Notes for others (not changed: outside this task's files)

- `event_log.js:332`: `entityHurt.health` holds the value from before the hit (see above). The reader no longer shows it. The recorder owner could drop the field or document it.
- In a world where the bots are operators, `chat.type.admin` console echoes (`[Server: Teleported ...]`) fill up the chat kinds. Bench bots are not operators, so this doesn't happen in benchmark runs.
- The inventory `cause` heuristic tagged a stack move inside `!tossItem` as `(collect)` (`slot 9 empty->cobblestone x13 (collect)`). That's recorder behaviour.
- DECISIONS #40 ("exclude self" from chestLidMove nearby players) is still open. The reader shows the own bot as `self` and doesn't remove it.

## Registration (for the integrator)

The exact diff is in `opt/event-log-cmd/registration.patch`. It was verified on the scratch copy (flag off byte-identical; flag on works).
- `src/agent/commands/index.js`:
  - after `import * as extG6 ...` add `import * as extG7 from './ext/G7-events.js';`
  - in `extCommandGroups`, after the G6 entry, add `{ file: 'G7-events', commands: extG7.commands, isAction: () => false },`
- `src/agent/library/index.js`:
  - after `import * as extG6 ...` add `import * as extG7 from './ext/G7-events.js';`
  - in `EXT_LIBRARIES`, after the G6 entry, add `{ file: 'G7-events', module: extG7, namespace: 'world' },`
