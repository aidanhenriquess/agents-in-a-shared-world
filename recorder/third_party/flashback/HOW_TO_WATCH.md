# Watching a run in 3D (Flashback)

> **Status 2026-11-27:** the server plugin is **not installed** (see `SOURCE.md`), so runs have no `flashback/`
> folder yet. These steps apply once a working Flashback Server build (1.2.3 or later) is in this folder.
> Until then, the 2D viewer (`BENCH/viewer/serve.py`) shows runs from the McRec recordings.

The server records each agent's view as a `.flashback` file. You watch those files in the Minecraft Java client with the **Flashback** mod (by Moulberry), which runs on Fabric. The recorded agents need no mod.

## 1. Install the client side (once)

Use the same game version as the server: **Minecraft Java 1.21.11**.

1. **Fabric Loader.** Install it for 1.21.11 with the official installer from https://fabricmc.net/use/installer/: choose "Client", game version 1.21.11, loader 0.20.1 (the newest stable loader for 1.21.11 on 2026-11-27). This adds a "fabric-loader-0.20.1-1.21.11" profile to the Minecraft Launcher.
2. **Fabric API**, which Flashback requires: `fabric-api-0.141.6+1.21.11.jar` from https://modrinth.com/mod/fabric-api (versions for 1.21.11).
3. **Flashback client mod:** `Flashback-0.39.10-for-MC1.21.11.jar` from https://modrinth.com/mod/flashback. It is version 0.39.10, released 2026-09-25.
   - sha1 `6435f1924b06d53dfc119c20d16eb5248f082cdd`
   - sha512 `eb2cb1ad543df6102c5c26a1272887ed0cbbb15332adeb5f4e32b3221e4570ad227cf1b390d9f11a4924e41a8b9f7dc2ae4f5bc8de1a7068a005d7ed449b9f66`

   Flashback's licence forbids re-uploading it, so download it yourself from Modrinth.
4. Put both jars in the client's `mods` folder: `~/Library/Application Support/minecraft/mods/` on macOS (create it if it is missing).
5. Start the "fabric-loader-…-1.21.11" profile once. The title screen then has a Flashback button.

## 2. Put a run's recordings where Flashback looks

Flashback lists the replays in `<game folder>/flashback/replays/`. On macOS that is `~/Library/Application Support/minecraft/flashback/replays/`.

Copy, don't move, the files of one cell from its run folder:

```bash
RUN="<campaign_out>/worlds/w0003__base"          # one cell
DEST="$HOME/Library/Application Support/minecraft/flashback/replays"
mkdir -p "$DEST"
cp "$RUN"/flashback/*.flashback "$DEST"/
```

Each agent has one file per segment, named `<agent>-<uuid>[-N].flashback`. A segment is at most 15 minutes, because the runner restarts the recordings so they do not fill the server's memory.

## 3. Watch

1. Start the Fabric profile, click **Flashback** on the title screen, and pick a replay.
2. Inside a replay, the timeline is at the bottom. Free camera, speed, keyframes and video export are in Flashback's own menus (https://modrinth.com/mod/flashback has a guide).
3. Each file is one agent's view: what that agent's client received (its loaded chunks, the entities near it), with its own movement as the camera. To follow another agent, open that agent's file. Areas no agent had loaded are not in any recording.

## Notes

- The client and the recording must be the same Minecraft version (1.21.11); Flashback refuses a mismatch.
- If a replay does not open, check `logs/latest.log` in the game folder. On the server side, `replay verify <file>` (console) decode-checks a file left in `plugins/FlashbackServer/replays/`.
- Telemetry: the runner writes the plugin's config with telemetry off before the plugin's first start (`SOURCE.md`). The Flashback client mod has its own settings; nothing here changes them.
