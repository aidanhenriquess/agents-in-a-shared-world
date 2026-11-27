#!/usr/bin/env python3
"""Match every action in <run>/expected.jsonl (written by scripted.mjs) to exactly one event in
<run>/recorder/events.jsonl, then check the run-level invariants. Stdlib only.

    python3 recorder/test/check_completeness.py <run_dir>

Checks: one-to-one matches (and no duplicate events for one-shot kinds), chest diff {dirt:+3}, gift pickup with the
right thrower, pos at 4 Hz +-10% (pos_ticks=5), final inventory = the bot's, seq gap-free, dropped == 0.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path


def load(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def pname(v) -> str | None:
    if isinstance(v, dict):
        return v.get("name")
    return v


def base_item(s: str | None) -> str | None:
    """'iron_pickaxe:1@12#abcd1234' -> 'iron_pickaxe:1'"""
    if s is None:
        return None
    return re.split(r"[@#]", s, 1)[0]


def matcher(exp: dict):
    k = exp["kind"]
    if k == "join":
        return lambda e: e["type"] == "join" and pname(e["player"]) == exp["player"] and e["observer"] is False
    if k == "quit":
        return lambda e: e["type"] == "quit" and pname(e["player"]) == exp["player"]
    if k == "inv_full":
        return lambda e: e["type"] == "inv_full" and pname(e["player"]) == exp["player"] and e["reason"] == exp["reason"]
    if k in ("block_place", "block_break"):
        return lambda e: (e["type"] == k and pname(e["player"]) == exp["player"] and e["block"] == exp["block"]
                          and e["mat"] == exp["mat"])
    if k == "craft":
        return lambda e: e["type"] == "craft" and pname(e["player"]) == exp["player"] and base_item(e["item"]) == exp["item"]
    if k == "container":
        return lambda e: (e["type"] == "container_close" and pname(e["player"]) == exp["player"]
                          and e["kind"] == exp["container_kind"] and e["diff"].get("dirt"))
    if k == "drop":
        return lambda e: e["type"] == "drop" and pname(e["player"]) == exp["player"] and base_item(e["item"]) == exp["item"]
    if k == "pickup":
        return lambda e: (e["type"] == "pickup" and pname(e["player"]) == exp["player"]
                          and base_item(e["item"]) == exp["item"])
    if k == "chat":
        return lambda e: e["type"] == "chat" and pname(e["player"]) == exp["player"] and e["text"] == exp["text"]
    if k == "command":
        return lambda e: e["type"] == "command" and pname(e["player"]) == exp["player"] and e["line"] == exp["line"]
    if k == "whisper":
        return lambda e: (e["type"] == "whisper" and e["from"] == exp["from"] and e["to"] == exp["to"]
                          and e["text"] == exp["text"])
    if k == "damage":
        return lambda e: (e["type"] == "damage" and pname(e["victim"]) == exp["victim"]
                          and pname(e["attacker"]) == exp["attacker"])
    if k == "smelt":
        return lambda e: (e["type"] == "smelt" and (e["source"] or "").startswith(exp["source"] + ":")
                          and (e["result"] or "").startswith(exp["result"] + ":"))
    if k == "furnace_take":
        return lambda e: e["type"] == "furnace_take" and pname(e["player"]) == exp["player"] and e["item"] == exp["item"]
    if k == "death":
        return lambda e: e["type"] == "death" and pname(e["player"]) == exp["player"]
    if k == "mark":
        return lambda e: e["type"] == "mark" and e["label"] == exp["label"]
    if k == "respawn":
        return lambda e: e["type"] == "respawn" and pname(e["player"]) == exp["player"]
    return None


# kinds where the recorder must not log the same action twice
ONE_SHOT = {"block_place", "block_break", "craft", "drop", "chat", "whisper", "death", "smelt", "furnace_take"}


def reconstruct_inventory(events: list[dict], player: str) -> dict[int, str]:
    inv: dict[int, str] = {}
    for e in events:
        if e["type"] == "inv_full" and pname(e["player"]) == player:
            inv = {int(s): it for s, it in e["slots"]}
        elif e["type"] == "inv" and pname(e["player"]) == player:
            for s, it in e["slots"]:
                if it is None:
                    inv.pop(int(s), None)
                else:
                    inv[int(s)] = it
    return {k: base_item(v) for k, v in inv.items()}


def main() -> int:
    run = Path(sys.argv[1])
    events = load(run / "recorder" / "events.jsonl")
    expected = load(run / "expected.jsonl")
    status = json.loads((run / "recorder" / "recorder_status.json").read_text())
    failures: list[str] = []
    results: dict = {}

    # ---- 1:1 matching
    used: set[int] = set()
    matched = 0
    n_actions = 0
    for exp in expected:
        if exp["kind"] == "final_inv":
            continue
        n_actions += 1
        m = matcher(exp)
        if m is None:
            failures.append(f"no matcher for {exp}")
            continue
        cands = [i for i, e in enumerate(events) if i not in used and m(e)]
        if not cands:
            failures.append(f"MISSING {json.dumps(exp)}")
            continue
        i = cands[0]
        used.add(i)
        matched += 1
        e = events[i]
        k = exp["kind"]
        if k == "container":
            if e["diff"] != exp["diff"]:
                failures.append(f"container diff {e['diff']} != {exp['diff']}")
            if e["self_diff"] != exp["self_diff"]:
                failures.append(f"container self_diff {e['self_diff']} != {exp['self_diff']}")
            if e.get("shared"):
                failures.append("container session marked shared")
            opens = [x for x in events if x["type"] == "container_open" and x["inv_id"] == e["inv_id"]]
            if len(opens) != 1:
                failures.append(f"container_open for {e['inv_id']}: {len(opens)}")
            results["container_close"] = {"diff": e["diff"], "self_diff": e["self_diff"], "shared": e["shared"],
                                          "dur_ms": e["dur_ms"]}
        if k == "pickup":
            ok = e["gift"] is True and e["thrower"] == exp["thrower"] and e["src"] == exp["src"]
            if not ok:
                failures.append(f"pickup attribution wrong: {e}")
            results["pickup"] = {x: e[x] for x in ("item", "gift", "thrower", "src", "src_player", "age_ms", "remaining")}
        if k == "whisper" and e.get("delivered") is not True:
            failures.append(f"whisper not delivered: {e}")
        if k == "damage":
            if e["cause"] != "ENTITY_ATTACK" or not (e["amount"] and e["amount"] > 0):
                failures.append(f"damage fields: {e}")
            if e["hp_before"] is None or e["hp_after_est"] is None or e["hp_after_est"] > e["hp_before"]:
                failures.append(f"damage hp fields: {e}")
        if k == "death" and exp.get("cause") and e["cause"] != exp["cause"]:
            failures.append(f"death cause {e['cause']} != {exp['cause']}")
    results["matched"] = f"{matched}/{n_actions}"

    # ---- duplicates for one-shot kinds
    for exp_kind in ONE_SHOT:
        want = sum(1 for x in expected if x["kind"] == exp_kind)
        players = {x.get("player") or x.get("from") for x in expected if x["kind"] == exp_kind}
        typ = exp_kind
        got = [e for e in events if e["type"] == typ and (typ == "smelt" or pname(e.get("player") or e.get("from")) in players)]
        if exp_kind in ("block_place", "block_break"):
            mats = {x["mat"] for x in expected if x["kind"] == exp_kind}
            got = [e for e in got if e["mat"] in mats]
        if len(got) != want:
            failures.append(f"{exp_kind}: expected exactly {want} events, recorder has {len(got)}")

    # ---- pos rate (4 Hz +-10%) per agent, from pos records while the agent was online and alive
    pos = [e for e in events if e["type"] == "pos"]
    rates = {}
    for agent in ("agent_01", "agent_02"):
        rows = [e for e in pos if agent in e["players"]]
        if len(rows) < 10:
            failures.append(f"too few pos rows for {agent}: {len(rows)}")
            continue
        dts = [b["tick"] - a["tick"] for a, b in zip(rows, rows[1:])]
        span_s = (rows[-1]["t"] - rows[0]["t"]) / 1000.0
        # exclude the dead period (gap > 2 s) from the wall-clock span
        gaps = sum((b["t"] - a["t"]) / 1000.0 for a, b in zip(rows, rows[1:]) if b["t"] - a["t"] > 2000)
        hz = (len(rows) - 1) / max(1e-9, span_s - gaps)
        rates[agent] = {"rows": len(rows), "hz": round(hz, 3), "median_tick_step": statistics.median(dts)}
        if not (3.6 <= hz <= 4.4):
            failures.append(f"pos rate for {agent} = {hz:.2f} Hz (want 4 +-10%)")
        if statistics.median(dts) != 5:
            failures.append(f"pos tick step median {statistics.median(dts)} != 5")
    results["pos"] = rates
    obs_in_pos = [e for e in pos if any(not n.startswith("agent_") for n in e["players"])]
    if obs_in_pos:
        failures.append(f"non-agent names in pos: {obs_in_pos[0]['players'].keys()}")

    # ---- final inventory = the bot's
    inv_res = {}
    for exp in expected:
        if exp["kind"] != "final_inv":
            continue
        want = {int(k): v for k, v in exp["slots"].items()}
        got = reconstruct_inventory(events, exp["player"])
        inv_res[exp["player"]] = {"bot": want, "recorder": got, "equal": want == got}
        if want != got:
            failures.append(f"final inventory mismatch for {exp['player']}: bot={want} recorder={got}")
    results["final_inventory"] = inv_res

    # ---- seq gap-free, dropped == 0, stream framing
    seqs = [e["seq"] for e in events]
    gaps = [(a, b) for a, b in zip(seqs, seqs[1:]) if b != a + 1]
    results["seq"] = {"first": seqs[0], "last": seqs[-1], "count": len(seqs), "gaps": len(gaps)}
    if gaps:
        failures.append(f"seq gaps: {gaps[:5]}")
    ends = [e for e in events if e["type"] == "stream_end"]
    results["dropped"] = status.get("dropped")
    if status.get("dropped") != 0 or any(e["dropped"] != 0 for e in ends):
        failures.append(f"dropped != 0: {status}")
    if status.get("written") != len(events):
        failures.append(f"recorder_status.written {status.get('written')} != lines {len(events)}")
    if not ends or ends[-1]["written"] != len(events):
        failures.append(f"stream_end.written mismatch: {ends[-1] if ends else None}")
    if events[0]["type"] != "stream_start" or events[1]["type"] != "setup_applied":
        failures.append("stream does not start with stream_start, setup_applied")
    ss = events[0]
    if not isinstance(ss.get("seed"), str) or not (ss.get("expect_seed") is None or isinstance(ss["expect_seed"], str)):
        failures.append(f"seeds must be JSON strings: seed={ss.get('seed')!r} expect_seed={ss.get('expect_seed')!r}")
    results["stream_start_seed"] = ss.get("seed")
    if status.get("errors"):
        failures.append(f"recorder errors: {status}")
    for e in events:
        if not ({"t", "tick", "seq", "type"} <= e.keys()):
            failures.append(f"record without t/tick/seq/type: {e}")
            break
    tiles = load(run / "recorder" / "map_tiles.jsonl") if (run / "recorder" / "map_tiles.jsonl").exists() else []
    results["tiles"] = len(tiles)
    if not tiles:
        failures.append("no map tiles written")
    types: dict[str, int] = {}
    for e in events:
        types[e["type"]] = types.get(e["type"], 0) + 1
    results["event_types"] = dict(sorted(types.items()))
    results["failures"] = failures
    results["ok"] = not failures
    (run / "completeness_result.json").write_text(json.dumps(results, indent=1) + "\n")
    print(json.dumps(results, indent=1))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
