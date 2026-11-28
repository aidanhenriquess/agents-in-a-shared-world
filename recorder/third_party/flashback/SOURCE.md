# Flashback Server: source check (2026-11-27). Status: NOT INSTALLED

No jar is in this folder. Nothing was downloaded.

## What was looked for

The Paper plugin "Flashback Server" (MIT) for Minecraft 1.21.11. The plan was to take it from GitHub releases or Modrinth (each with a published hash), or from CurseForge, and verify the hash.

| | Value |
|---|---|
| Project | Flashback Server, by Zeffut. It is not affiliated with the Flashback mod or its author |
| Source | https://github.com/Zeffut/FlashbackServer (MIT; last push 2026-10-22, commit `2a1549593b`) |
| Versions in the source | 1.0.0, 1.1.0 and 1.2.0 (tagged 2026-06-04), then 1.2.3 (2026-09-05) and 1.2.4 (2026-09-25, `gradle.properties`) |

## Why it was not installed

1. **No official build with a published hash can be reached.**
   - **GitHub:** the repository has tags but no releases, so it has no release assets. Its CI uploads only test results, not jars.
   - **Modrinth:** `RELEASING.md` names project `VjvpZ4XD` (`flashback-server`) as the release channel for 1.2.3 and 1.2.4. Today both `api.modrinth.com/v2/project/VjvpZ4XD` and `/project/flashback-server` return 404, and the web page says "Project not found".
   - **CurseForge:** project 1604831 lists only `FlashbackServer-1.2.2.jar` (file 8405700, uploaded 2026-07-10, MC 1.21.5–1.21.11). The page shows no hash, and no 1.2.2 tag or commit exists in the repository.
2. **The only reachable build (1.2.2) predates the fix that makes recordings open in the Flashback client.** Commit `70092441f8`, "record Flashback-client-compatible packets", dated 2026-09-02 and first released in 1.2.3, says two things about the earlier builds:
   - They copied the outbound packet stream verbatim, and about 32% of it was packet types the client refuses. A file with any such packet is unopenable.
   - `ReplayFiles` hardcoded the version string "1.21.5". The client compares that against its own version and refuses a mismatch, so "every recording from every other version was unopenable".

   On our 1.21.11 server, 1.2.2 would therefore write files that the 1.21.11 client cannot open.
3. **A memory risk for long cells, in every version.** `FlashbackRecorder` keeps a whole recording in the Paper heap until the recording stops. Each agent's full outbound packet stream sits in the 4 GB heap for the length of the recording, and a cell runs for up to 2.5 h with 6 agents. The runner splits recordings into segments for this reason (`--flashback-segment-min`, default 15).

The other conditions were checked in the source, at `main` and the 1.2.x tags, and are met:
- **No dependencies.** It uses Netty and Gson from Paper.
- **Invisible to players.** The packet tap is pass-through: it copies each outbound packet and forwards it unchanged. `/replay` replies only to the command sender, here the console. Start and stop send nothing to the recorded player. It has no listeners that act on players, and auto-clips happen only for players a `/replay clip arm` armed.
- **Telemetry can be turned off.** PostHog telemetry is on by default. `telemetry.enabled: false` disables it, and so does an empty `telemetry.posthog.project-key`. The config is read in `onEnable`, before the `plugin_enabled` event.

## What is ready if a working build is added

Put exactly one jar here, for example 1.2.4 or later built from a pinned commit, or downloaded from Modrinth if the project comes back. Then add this file's table entries: the URL, the version, the sha256 and the licence.

- **Kit:** a campaign with `"flashback": {"enabled": true}` pins the jar in `<out>/jars/`, records its sha256 in `state.json`, installs it into `server_work/plugins/`, and refuses a different jar on `--resume`.
- **Runner:** `stage_w/run_world.py --flashback-jar` does the following:
  - writes `plugins/FlashbackServer/config.yml` before the first start, with `telemetry.enabled: false`, an empty PostHog key, the host `http://127.0.0.1:9` and `auto-clip-on-death: false`;
  - sends `replay start players <agent>` from the console when each agent joins, and again after an agent rejoins;
  - restarts each recording every `segment_min` minutes;
  - at the end sends `replay stop players <agent>` before Mindcraft stops;
  - moves the new `*.flashback` files from `plugins/FlashbackServer/replays/` into `<run>/flashback/`.
- **Records:** `run_meta.flashback` holds `enabled`, `jar_sha256`, `files` and `log`.

This path has not been run, because no usable jar exists. The live mock campaign skips its "Flashback files exist" check, and says so.

Sources: https://github.com/Zeffut/FlashbackServer (README, RELEASING.md, `core/src/main/resources/config.yml`, `FlashbackServerPlugin.java`, `Telemetry.java`, `RecordingManager.java`, `PacketCapture.java`, `FlashbackRecorder.java`, `ReplayCommand.java`, and commit `70092441f8`); https://www.curseforge.com/minecraft/bukkit-plugins/flashback-server/files/all; https://api.modrinth.com/v2/project/VjvpZ4XD (404).
