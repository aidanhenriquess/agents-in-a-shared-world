# McRec viewer: replay and live view of recorded worlds

A local browser viewer for the run folders described in `recorder/INTERFACES.md` (sections 1, 4–6 and 8). It uses
only the Python standard library and plain HTML/CSS/JS: no npm, no CDN, no downloads, and it works offline. The
server binds to `127.0.0.1` only.

## Run it

```bash
# a whole campaign: every worlds/<world>__<condition>/ folder becomes a run in the picker
python3 viewer/serve.py --root <campaign_out>
# or one run folder
python3 viewer/serve.py --root <campaign_out>/worlds/w0003__base
# then open
open http://127.0.0.1:8765
```

Options: `--port 8765`; `--prebuild` (index every run before serving); `--cache-root DIR` (keep indexes in `DIR`
instead of `<run>/viewer_cache/`, e.g. for read-only archives); `-v` (log requests).

**Replay.** Pick a run at the top. The first open of a run builds `<run>/viewer_cache/`. Building takes about 2–5 s
for 100 MB of `events.jsonl` plus agent logs. Later opens, including after a server restart, read the cache in
milliseconds. The cache is rebuilt automatically when the size or mtime of any source file changes. Gzipped logs
(`events.jsonl.gz`, `agent_NN.jsonl.gz`, …) are read directly. If both forms exist, the plain `.jsonl` wins.

**Live, during a world.** Start the same command on the campaign folder while the runner is going. A run whose files
changed in the last 90 s and has no `t_stop_begin` in `run_meta.json` is marked LIVE. It is preferred when the page
loads, and Live mode switches on by itself. With **Live** on, the page polls `/live` every second, appends the new
positions, events, chat and tiles, and follows "now". Scrub back to stop following; press play or drag to the end to
follow again. New worlds in the campaign appear in the picker when the page is reloaded. New agent files are picked up
automatically. Reloading a live run rebuilds its index once, up to the current end of the files, and live tailing
continues from there.

## What you see

- **Map**: tiles from `map_tiles.jsonl` (1 px per block; the latest version of each chunk, or "map as of slider
  time"). Drag to pan, scroll to zoom. There is a scale bar and a cursor readout of x, z, surface y and top block.
  The world border is drawn dashed, with spawn and spawn slots marked.
- **Agents**: coloured dots with names and heading, plus a 1 Hz path trail (length is selectable; toggle per agent
  in the lane header or under Filters). Positions are interpolated from the 4 Hz stream. A faded dot means the
  agent hasn't been seen for over 2.5 s (dead or offline). Click a dot, or a lane title, to follow that agent.
- **Markers** for the last 30 s to all of the run: block place (green squares) and break (orange ×); container
  sessions (brown squares with a green or red outline for put or take; the tooltip shows the container diff and the
  player diff); gifts as gold arrows from where the item was thrown to the receiver; drops; damage (red rings);
  deaths (big ×); mob deaths. Mobs are drawn as dots (hostile in red, with a dashed line to their target player), and
  items on the ground can be shown too. Hover for details; click a marker to jump to its time.
- **Timeline**: play or pause at ×1, ×4, ×16 or ×64. Previous/next jumps to an event of a chosen type. The strip
  shows decision density plus ticks for deaths, gifts, chat, whispers, containers and marks; a red line marks
  `t_stop_begin`.
- **Chat**: public chat, and whispers tagged `from → to` in violet. Observer lines are marked and hidden by default.
  Agent-side `message_sent` lines can be shown too. Click a line to jump there. Lines after the cursor are hidden,
  or dimmed with "show upcoming".
- **Events**: every discrete event near the cursor, filtered by type and agent.
- **Lanes, one per agent**: health and food (server vitals, falling back to the agent's `state`); progress towards
  `run_meta.stop.n` (non-empty decisions unless `stop.count` is `"all"`); current action; LLM latency (last call and
  mean of the last 20); inventory (from `state`). Below that are the last 8 decision cards: command, args, pre_text,
  the reply (click to expand; long replies load in full on demand), the command result and the LLM latency. Click a
  card to jump to its time.
- **Filters & layers**: event types, agents, observer events, map layers, trail and marker spans.
- Light, dark or auto theme (the button at the top right). Keys: Space play/pause, ←/→ ±5 s (Shift ±60 s),
  `[` `]` previous/next event, F fit, L live, +/− zoom.

## API (JSON, gzip when accepted, times in epoch ms on the host clock)

| endpoint | returns |
|---|---|
| `/api/runs` | runs under `--root`: id, world, condition, seed (as a string, since 64-bit), status, live, agents, duration_s |
| `/api/run/<id>/meta` | `run_meta.json`, an index summary (counts, per-agent stats, border, spawn, chunks, tile bbox, live `cursor`), `recorder_status.json` and the stop rule. Rebuilds the cache if it is stale |
| `/api/run/<id>/tracks` | 1 Hz positions per player, columnar and delta-coded: `t` (s from `t0`), `x/y/z` (×0.1 block), plus `dims` change points |
| `/api/run/<id>/window?from=&to=` | 4 Hz `pos` (columns `t,d,x,y,z,yaw,f`), `mobs`, `items` and `vitals` rows for `from ≤ t < to` (at most 15 min) |
| `/api/run/<id>/events` | every discrete event from both sources, merged and sorted by `t`. Each event has `t` (ms), `k` (kind) and `a` (agent/player); see below |
| `/api/run/<id>/decision?a=&t=` | the full reply and pre_text of a decision whose preview was cut (`rt: true`) |
| `/api/run/<id>/tiles[?at=t]` | the latest tile (base64 `rgb`) per chunk plus `versions` `[t,dim,cx,cz,v,why]`; or the map as of `t` |
| `/api/run/<id>/tile?dim=&cx=&cz=` | the `h`, `top` and `pal` of one chunk (used for the hover readout) |
| `/api/run/<id>/live?cursor={relpath:offset}[&norm=1][&lines=0]` | new complete lines (up to 2 MB per file per poll) of the growing plain files: `recorder/events.jsonl`, `recorder/map_tiles.jsonl` and `mindcraft/agent_*.jsonl`. New agent files start at offset 0. Returns the next `cursor` and `more`. With `norm=1` it also returns the lines normalised like the index (`events`, `win`, `tiles`). The cursor is stateless, and the initial one is `summary.cursor` |

Event kinds (`k`):
- From the server stream: `block_place`, `block_break`, `container` (one per session at close: `diff`, `sdiff`
  (self_diff), `t0`, `dur`, `shared`), `drop`, `pickup` (`gift`, `from` = thrower, and for gifts `p0` → `p1`),
  `damage` (`v` victim, `at` attacker), `death`, `respawn`, `mob_death`, `chat` (`obs` for observers), `whisper`
  (`a` → `to`), `command`, `craft`, `sign`, `explode`, `bucket`, `bed`, `consume`, `tool_break`, `smelt`,
  `furnace_take`, `join`, `quit`, `dim_change`, `mark`, `world_state`, `stats`, `stream_start`, `setup`, `stream_end`.
- From the agent logs: `decision` (`cmd`, `args`, `pre`, `reply` = the reply after pre_text, `rt` if cut, `pe`
  parse error, `empty`), `message_sent`, `chat_in`, `state` (`inv` only when it changed), `agent_death`,
  `agent_respawn`, `llm` (`lat`, `pt`, `ct`), `command_result`, `action_start`, `action_end`, plus any other
  event name as is.
- Not listed, only counted (`summary.raw_counts`): `inv`, `inv_full`, `block_drop`, `item_merge`, `item_despawn`,
  `mob_seen`, `mob_gone`, `container_open` and the agents' `world_event`.

## Files

- `serve.py`: the HTTP server and API.
- `recindex.py`: run discovery, the normaliser, the cache builder and live tailing. Run
  `python3 viewer/recindex.py <run_dir> [--force]` to build or check one cache and print the summary.
- `static/`: `index.html`, `app.js`, `style.css` and `favicon.svg`.
- `make_large_run.py`: a synthetic ~100 MB run made by scaling the fixture, used only for load tests; never commit
  its output.
- `test_viewer.py`: the tests.

`viewer_cache/` (in each run folder) holds `manifest.json`, `events.json.gz`, `tracks.json.gz`, `tiles*.json.gz`,
`decisions.json.gz` and one `win_<minute>.jsonl.gz` per minute (the raw sampled lines). Files are written
atomically and only ever overwritten. A smaller rebuild leaves stale window files in place, and they are ignored.

## Tests

```bash
python3 viewer/test_viewer.py                    # ~20 s, includes the ~100 MB synthetic run
MCREC_SKIP_LARGE=1 python3 viewer/test_viewer.py # ~3 s
node --check viewer/static/app.js                # JS syntax (also run by the tests when node is installed)
```

The tests cover:
- the index and every endpoint on a copy of `recorder/fixtures/sample_run` (1 gift arrow; 2 container sessions
  `bread:+5` and `bread:-2`; 1 whisper; 1 death; 15 decisions per agent; …);
- gzip inputs, including a truncated gzip;
- fast and slow parse paths;
- rebuild on change;
- live tailing: half of each file, then the rest appended in odd byte chunks, a new agent file mid-run, and the 2 MB
  cap;
- the open-time and payload targets on the synthetic run.

Work folders go to `viewer/.test_tmp/` (git-ignored) and are removed afterwards.
