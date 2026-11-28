# Watching a run in 3D (Flashback)

> **Status 2026-11-27:** the server plugin is built from source and pinned here (`FlashbackServer-1.2.4-2a15495.jar`,
> see `SOURCE.md`). A campaign with `"flashback": {"enabled": true}` records every agent; its cells then have a
> `flashback/` folder. The 2D viewer (`BENCH/viewer/serve.py`) works without it, from the McRec recordings.

The server records each agent's view as a `.flashback` file. You watch those files in the Minecraft Java client with the
**Flashback** mod (by Moulberry), which runs on Fabric. The recorded agents need no mod.

## 1. Install the client side (once)

Use the same game version as the server: **Minecraft Java 1.21.11**. Versions checked on 2026-11-27 (Modrinth and
meta.fabricmc.net); they are the newest for 1.21.11.

1. **Fabric Loader 0.20.1** (stable). Run the official installer, https://fabricmc.net/use/installer/
   (`fabric-installer-1.1.2.jar`): choose "Client", Minecraft 1.21.11, loader 0.20.1. This adds a
   "fabric-loader-0.20.1-1.21.11" profile to the Minecraft Launcher.
2. **Fabric API 0.141.6+1.21.11**, which Flashback requires: `fabric-api-0.141.6+1.21.11.jar` from
   https://modrinth.com/mod/fabric-api/versions (filter 1.21.11). sha1 `c98467cbbaf4d197377266795ae015f4130d65b6`.
3. **Flashback 0.39.10**: `Flashback-0.39.10-for-MC1.21.11.jar` from https://modrinth.com/mod/flashback/versions
   (filter 1.21.11; released 2026-09-25, the newest for 1.21.11).
   - sha1 `6435f1924b06d53dfc119c20d16eb5248f082cdd`
   - sha512 `eb2cb1ad543df6102c5c26a1272887ed0cbbb15332adeb5f4e32b3221e4570ad227cf1b390d9f11a4924e41a8b9f7dc2ae4f5bc8de1a7068a005d7ed449b9f66`

   Flashback's licence forbids re-uploading it, so download it yourself from Modrinth. It needs Java 21 or newer
   (the launcher brings its own) and Fabric API 0.107 or newer.
4. Put both jars in the client's `mods` folder: `~/Library/Application Support/minecraft/mods/` on macOS (create it
   if it is missing). Check: `shasum ~/Library/Application\ Support/minecraft/mods/*.jar`.
5. Start the "fabric-loader-0.20.1-1.21.11" profile once. The title screen then has a Flashback button.

## 2. Copy a cell's recordings to the client, as `.zip`

The Flashback client lists only files that end in **`.zip`**, in `<game folder>/flashback/replays/` and in its
subfolders (one level). On macOS the game folder is `~/Library/Application Support/minecraft` (or the profile's own
"Game directory" if you set one in the launcher). The server plugin names its files `.flashback`; the content is the
same zip, so copying them under a `.zip` name is all it takes.

The runner moves each cell's files into `<run>/flashback/replays/`. Copy (never move) one cell into its own subfolder:

```bash
RUN="<campaign_out>/worlds/w0003__base"          # one cell's run folder
DEST="$HOME/Library/Application Support/minecraft/flashback/replays/$(basename "$RUN")"
mkdir -p "$DEST"
find "$RUN/flashback" -name '*.flashback' | while read -r f; do
  cp -p "$f" "$DEST/$(basename "${f%.flashback}").zip"     # -p keeps the save time the client shows and sorts by
done
```

Each agent has one file per segment: `<agent>-<uuid>.flashback`, then `-1`, `-2`, ... in time order. A segment is at
most 15 minutes (`flashback.segment_min`), because the runner restarts the recordings so they do not fill the
server's memory. Every segment opens on its own. In the client's list every segment of an agent is titled with the
agent's name (for example `agent_01`), with its save time and its length.

Optional check before copying (server side, read only):
`python3 BENCH/recorder/third_party/flashback/check_replay.py "$RUN/flashback"` checks each file's zip, metadata
(1.21.11 / protocol 774 / data version 4671) and packet stream against what the client 0.39.10 opens.

## 3. Watch

1. Start the Fabric profile, click **Flashback** on the title screen, open the cell's folder, and pick a replay.
2. Inside a replay, the timeline is at the bottom. Free camera, speed, keyframes and video export are in Flashback's
   own menus (https://modrinth.com/mod/flashback has a guide).
3. Each file is one agent's view: what the server sent that agent's client (its loaded chunks, the entities near it),
   with the agent itself as the camera. To follow another agent, open that agent's file. Areas no agent had loaded
   are in no recording.

What a replay does not show, because the client cannot replay those packet types (the plugin leaves them out):
player chat between agents (the McRec recording and the agent logs have it), open inventories and containers,
and the agent's own position packets (its movement comes from the plugin's per-tick positions instead). System
messages, blocks, entities, items, health and the world itself are in it.

## Notes

- The client and the recording must be the same Minecraft version: Flashback refuses a recording whose protocol is
  not its own (774 for 1.21.11), and warns on another data version.
- If a replay does not open, check `logs/latest.log` in the game folder. On the server side, `replay verify <file>`
  (console) decode-checks a file left in `plugins/FlashbackServer/replays/`.
- Telemetry: the runner writes the plugin's config with telemetry off before the plugin's first start (`SOURCE.md`).
  The Flashback client mod has its own settings; nothing here changes them.
