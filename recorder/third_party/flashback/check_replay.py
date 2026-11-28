#!/usr/bin/env python3
"""Checks Flashback Server recordings (.flashback = a zip) against what the Flashback client mod 0.39.x for Minecraft
1.21.11 opens. Standard library only; read only.

    python3 recorder/third_party/flashback/check_replay.py <file.flashback|folder> [...] [--json out.json] [--quiet]

Per file:
  - the zip opens and holds metadata.json plus every chunk file metadata.json lists;
  - metadata: uuid and name present (the client skips a file without them), protocol_version 774 (the client refuses
    to open any other), data_version 4671 (another one only gets a warning), version_string "1.21.11";
  - every chunk: magic 0xD780E884, the action registry, the snapshot and the action stream parse to the last byte;
    the number of next_tick actions equals the chunk's duration, and the durations add up to total_ticks;
  - chunk 0's snapshot has configuration packets, the login packet and create_local_player (the replay's camera);
  - no game packet is one of the 54 types the client 0.39.10 refuses (an UnsupportedPacketException there stops the
    replay from opening); packet ids are named with minecraft-data's 1.21.11 table when mindcraft-ce is installed.
Also reports sizes (file, uncompressed), ticks, bytes per minute and the biggest packet types.
Exit 0 when every file passes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import io
import json
import struct
import sys
import zipfile
from pathlib import Path

EXPECT = {"version_string": "1.21.11", "protocol_version": 774, "data_version": 4671}  # Mojang version.json
MAGIC = 0xD780E884
GAME, CONFIG = "flashback:action/game_packet", "flashback:action/configuration_packet"
NEXT_TICK, LOCAL_PLAYER = "flashback:action/next_tick", "flashback:action/create_local_player"
# The 54 clientbound packet types Flashback 0.39.10 (1.21.11) refuses, in minecraft-data names (+ bundle_delimiter).
REFUSED = {
    "statistics", "acknowledge_player_digging", "chunk_batch_finished", "chunk_batch_start", "tab_complete",
    "declare_commands", "close_window", "window_items", "craft_progress_bar", "cookie_request", "set_cooldown",
    "chat_suggestions", "custom_payload", "custom_report_details", "debug_sample", "hide_message", "kick_disconnect",
    "unload_chunk", "keep_alive", "trade_list", "open_horse_window", "rel_entity_move", "entity_move_look",
    "entity_look", "move_minecart", "open_book", "open_window", "open_sign_entity", "ping", "craft_recipe_response",
    "abilities", "player_chat", "end_combat_event", "enter_combat_event", "death_combat_event", "position",
    "ping_response", "recipe_book_add", "recipe_book_remove", "recipe_book_settings", "select_advancement_tab",
    "server_links", "camera", "update_view_position", "update_view_distance", "set_cursor_item",
    "simulation_distance", "start_configuration", "store_cookie", "nbt_query_response", "test_instance_block_status",
    "set_ticking_state", "step_tick", "transfer", "advancements", "declare_recipes", "bundle_delimiter",
}
BENCH = Path(__file__).resolve().parents[3]
PROTOCOL_JSON = BENCH / "mindcraft-ce/node_modules/minecraft-data/minecraft-data/data/pc/1.21.11/protocol.json"


def packet_names() -> dict[int, str]:
    try:
        d = json.loads(PROTOCOL_JSON.read_text())
        m = d["play"]["toClient"]["types"]["packet"][1][0]["type"][1]["mappings"]
        return {int(k, 16): v for k, v in m.items()}
    except (OSError, KeyError, IndexError, ValueError):
        return {}


def varint(b: io.BytesIO) -> int:
    out = shift = 0
    while True:
        c = b.read(1)
        if not c:
            raise ValueError("EOF in varint")
        out |= (c[0] & 0x7F) << shift
        if not c[0] & 0x80:
            return out
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def read_actions(b: io.BytesIO, end: int, reg: list[str], acc: dict, names: dict[int, str]) -> list[str]:
    seen = []
    while b.tell() < end:
        aid = varint(b)
        (size,) = struct.unpack(">i", b.read(4))
        payload = b.read(size)
        if size < 0 or len(payload) != size:
            raise ValueError(f"action payload truncated at {b.tell()}")
        ident = reg[aid] if aid < len(reg) else f"?{aid}"
        seen.append(ident)
        acc["actions"][ident] = acc["actions"].get(ident, 0) + 1
        acc["action_bytes"][ident] = acc["action_bytes"].get(ident, 0) + size
        if ident == GAME and payload:
            pid = varint(io.BytesIO(payload))
            nm = names.get(pid, f"id{pid}")
            p = acc["packets"].setdefault(nm, [0, 0])
            p[0] += 1
            p[1] += size
    if b.tell() != end:
        raise ValueError("action block overran its end")
    return seen


def check_file(path: Path, names: dict[int, str]) -> dict:
    r: dict = {"file": str(path), "bytes": path.stat().st_size, "problems": []}
    prob = r["problems"]
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        prob.append(f"not a zip: {e}")
        return r
    with z:
        entries = {i.filename: i for i in z.infolist()}
        r["entries"] = sorted(entries)
        r["uncompressed_bytes"] = sum(i.file_size for i in entries.values())
        if "metadata.json" not in entries:
            prob.append("no metadata.json")
            return r
        meta = json.loads(z.read("metadata.json"))
        r["metadata"] = {k: v for k, v in meta.items() if k != "chunks"}
        for k in ("uuid", "name", "chunks"):
            if k not in meta:
                prob.append(f"metadata has no {k} (the client skips the file)")
        for k, want in EXPECT.items():
            if meta.get(k) != want:
                prob.append(f"metadata {k} = {meta.get(k)!r}, expected {want!r}")
        acc = {"actions": {}, "action_bytes": {}, "packets": {}}
        ticks_total = 0
        for i, (cname, cmeta) in enumerate((meta.get("chunks") or {}).items()):
            if cname not in entries:
                prob.append(f"chunk {cname} listed but missing")
                continue
            data = z.read(cname)
            b = io.BytesIO(data)
            try:
                (magic,) = struct.unpack(">I", b.read(4))
                if magic != MAGIC:
                    prob.append(f"{cname}: magic {magic:#x}")
                    continue
                reg = []
                for _ in range(varint(b)):
                    n = varint(b)
                    reg.append(b.read(n).decode())
                (snap,) = struct.unpack(">i", b.read(4))
                snap_seen = read_actions(b, b.tell() + snap, reg, acc, names)
                stream_seen = read_actions(b, len(data), reg, acc, names)
            except (ValueError, struct.error, UnicodeDecodeError) as e:
                prob.append(f"{cname}: does not parse: {e}")
                continue
            nt = stream_seen.count(NEXT_TICK)
            ticks_total += nt
            if nt != cmeta.get("duration"):
                prob.append(f"{cname}: {nt} next_tick actions, metadata duration {cmeta.get('duration')}")
            if i == 0:
                r["snapshot_actions"] = len(snap_seen)
                for need in (CONFIG, GAME, LOCAL_PLAYER):
                    if need not in snap_seen:
                        prob.append(f"{cname}: snapshot has no {need} (is the replay's start renderable?)")
        if ticks_total != meta.get("total_ticks"):
            prob.append(f"next_tick total {ticks_total} != metadata total_ticks {meta.get('total_ticks')}")
        r["ticks"] = ticks_total
        r["minutes"] = round(ticks_total / 20 / 60, 2)
        refused = sorted(n for n in acc["packets"] if n in REFUSED)
        if refused:
            prob.append(f"packet types the client refuses: {refused}")
        r["actions"] = acc["actions"]
        r["packets_by_bytes"] = dict(sorted(acc["packets"].items(), key=lambda kv: -kv[1][1])[:12])
        if ticks_total:
            per_min = 20 * 60 / ticks_total
            r["file_bytes_per_min"] = round(r["bytes"] * per_min)
            r["uncompressed_bytes_per_min"] = round(r["uncompressed_bytes"] * per_min)
    r["ok"] = not prob
    return r


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json", default=None, help="write the full results here")
    ap.add_argument("--quiet", action="store_true", help="one line per file")
    a = ap.parse_args()
    files: list[Path] = []
    for p in map(Path, a.paths):
        files += sorted(p.rglob("*.flashback")) + sorted(p.rglob("*.zip")) if p.is_dir() else [p]
    if not files:
        print("no .flashback files found")
        return 1
    names = packet_names()
    res = [check_file(f, names) for f in files]
    for r in res:
        m = r.get("metadata") or {}
        print(f"{'OK  ' if r['ok'] else 'FAIL'} {r['file']}: {r['bytes'] / 1e6:.2f} MB "
              f"({r.get('uncompressed_bytes', 0) / 1e6:.2f} MB unzipped), {r.get('minutes')} min, "
              f"{m.get('version_string')}/{m.get('protocol_version')}/{m.get('data_version')}"
              + ("" if r["ok"] else f"; {'; '.join(r['problems'])}"))
        if not a.quiet and r["ok"]:
            top = ", ".join(f"{k} {v[1] / 1e6:.2f} MB" for k, v in list(r["packets_by_bytes"].items())[:5])
            print(f"     actions {sum(r['actions'].values())}, snapshot {r.get('snapshot_actions')}; biggest: {top}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1) + "\n")
    return 0 if all(r["ok"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
