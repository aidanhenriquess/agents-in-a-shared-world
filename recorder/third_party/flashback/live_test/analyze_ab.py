#!/usr/bin/env python3
"""Summarizes ab_result.json (fb_live.py) into the numbers for SOURCE.md."""
import json
import statistics as S
import sys
from pathlib import Path

R = json.loads(Path(sys.argv[1]).read_text())


def window(v):
    ev = v["events"]
    t0 = next((e["t"] for e in ev if e.get("event") == "phase recording_started"), None)
    t1 = next((e["t"] for e in ev if e.get("heap") == "before_final_stop"), None)
    return t0, t1


def spark_summary(v, t0, t1, exclude=()):
    rows = [r for r in v["spark"] if t0 + 10 <= r["t"] <= t1 and not any(a <= r["t"] <= b for a, b in exclude)]
    if not rows:
        return {}
    return {"n": len(rows), "med_mean": round(S.mean(r["med"] for r in rows), 2),
            "p95_mean": round(S.mean(r["p95"] for r in rows), 2), "max_max": max(r["max"] for r in rows),
            "max_median": S.median(r["max"] for r in rows)}


out = {}
for name, v in R.items():
    t0, t1 = window(v)
    restarts = [e["t"] for e in v["events"] if str(e.get("event", "")).startswith("restart")]
    heaps = [e for e in v["events"] if "heap" in e]
    gcs = [(e["t"] - 3, e["t"] + 12) for e in heaps]
    after_restart = [r for r in v["spark"] for t in restarts if t - 2 <= r["t"] <= t + 12]
    o = {"spark_moving_excl_gc_and_restarts": spark_summary(v, t0, t1, exclude=gcs + [(t - 2, t + 12) for t in restarts]),
         "spark_after_restarts": [(round(r["t"] - t0), r["med"], r["p95"], r["max"]) for r in after_restart],
         "mcrec": {k: v["mcrec"][k] for k in ("intervals", "ticks", "tps", "mspt", "mcrec_main_ms_per_tick", "records", "dropped")},
         "heap": [(e["heap"], e.get("used_mb")) for e in heaps],
         "warn_error": v["warn_error_lines"][:15], "fb_console": [l for l in v["fb_console"] if "lasted" not in l][:40]}
    if v.get("check_replay"):
        files = []
        for r in v["check_replay"]:
            files.append({"file": Path(r["file"]).name, "ok": r["ok"], "MB": round(r["bytes"] / 1e6, 3),
                          "unzipped_MB": round(r.get("uncompressed_bytes", 0) / 1e6, 3), "min": r.get("minutes"),
                          "meta": {k: (r.get("metadata") or {}).get(k) for k in ("name", "version_string", "protocol_version", "data_version")},
                          "actions": sum((r.get("actions") or {}).values()), "problems": r["problems"],
                          "top": {k: round(b[1] / 1e6, 3) for k, b in list((r.get("packets_by_bytes") or {}).items())[:6]}})
        o["files"] = files
        per = {}
        for f, r in zip(files, v["check_replay"]):
            a = f["meta"]["name"]
            p = per.setdefault(a, {"MB": 0, "unzipped_MB": 0, "min": 0, "actions": 0})
            p["MB"] += f["MB"]; p["unzipped_MB"] += f["unzipped_MB"]; p["min"] += f["min"] or 0; p["actions"] += f["actions"]
        for a, p in per.items():
            p["MB_per_15min"] = round(p["MB"] / p["min"] * 15, 1) if p["min"] else None
            p["unzipped_MB_per_15min"] = round(p["unzipped_MB"] / p["min"] * 15, 1) if p["min"] else None
            p["heap_est_MB_per_15min"] = round((p["unzipped_MB"] + p["actions"] * 48 / 1e6) / p["min"] * 15, 1) if p["min"] else None
        o["per_agent"] = per
        o["check_replay_out"] = v.get("check_replay_out")
        o["verify"] = [e.get("line") for e in v["events"] if "verify" in e]
        o["plugin_dir"] = v.get("plugin_dir")
    b = v.get("bots") or {}
    o["restarts_saved"] = [(r["seg"], [str(x)[-90:] if x else None for x in r["saved"]]) for r in b.get("restarts", [])]
    o["final_saved"] = [str(x)[-90:] if x else None for x in b.get("final_saved", [])]
    out[name] = o

# bot visibility diff
vis = {}
if "off" in R and "on" in R:
    for bot in ("agent_01", "agent_02"):
        a = R["off"]["bots"]["obs"][bot]
        b = R["on"]["bots"]["obs"][bot]
        d = {}
        for k in ("titles", "actionbar", "bossbars", "scoreboards", "teams", "tab_joined", "tab_left", "tab_final",
                  "player_entities", "commands_root", "resource_packs", "kicked"):
            d[k] = {"off": a.get(k), "on": b.get(k), "same": a.get(k) == b.get(k)}
        d["messages"] = {"off": [m["text"] for m in a["messages"]], "on": [m["text"] for m in b["messages"]]}
        d["packet_types_only_on"] = sorted(set(b["packets"]) - set(a["packets"]))
        d["packet_types_only_off"] = sorted(set(a["packets"]) - set(b["packets"]))
        for k in ("player_info", "player_remove", "system_chat", "player_chat", "boss_bar", "set_title_text",
                  "action_bar", "scoreboard_objective", "teams", "spawn_entity", "declare_commands", "playerlist_header"):
            d.setdefault("packet_counts", {})[k] = (a["packets"].get(k, 0), b["packets"].get(k, 0))
        d["entity_kinds_only_on"] = sorted(set(b["entities"]) - set(a["entities"]))
        d["entity_kinds_only_off"] = sorted(set(a["entities"]) - set(b["entities"]))
        vis[bot] = d
out["visibility"] = vis
print(json.dumps(out, indent=1, default=str))
