#!/usr/bin/env python3
"""Checks of one validate_campaign_mock.sh scenario (the kit's campaign mode against the fake Anthropic API).

  CHECK_FAKE_KEY=<fake key> python check_campaign_mock.py <scenario> <out> <campaign.json> <mock_stats.json> <exit_code>

scenario main: every cell ends ok with decisions_reached; every pool world has a new seed and the seeds agree across
the pool, the ledger, run_meta (world and conditions), Paper and the recorder; setup_applied matches the request;
the agents' spawn slots and first positions are on the ring; the ledger order is the plan order (with the kill and
resume: the killed attempt is closed as crashed and set aside, the cell runs again in batch 2); a key scan ran after
every cell and the gzip only after it; no "!sendMessage(" text in public chat; the scripted social commands ran;
recorder files and counters; Flashback files, one or more per agent, each passing
recorder/third_party/flashback/check_replay.py, and the final stop saved every agent (or SKIP when no Flashback jar
is installed).
scenario budget: the smoke cell ran and every block after it was skipped by the budget.
scenario key_leak: the key scan found the key, the campaign stopped (exit 3), nothing was gzipped, no cell started
after it, and the key is not printed in the kit's log.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
BENCH = KIT.parent.parent.parent
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(BENCH / "common"))
import campaign as C  # noqa: E402
import worldpool as WP  # noqa: E402

FAILS: list[str] = []
SKIPS: list[str] = []


def check(cond, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what, flush=True)
    if not cond:
        FAILS.append(what)


def skip(what: str) -> None:
    print("  SKIP " + what, flush=True)
    SKIPS.append(what)


def first_records(path: Path, types: set, limit: int = 5000) -> dict:
    out: dict = {}
    if not path.exists():
        return out
    with open(path) as fh:
        for i, line in enumerate(fh):
            if i > limit:
                break
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") in types and r["type"] not in out:
                out[r["type"]] = r
    return out


def events(path: Path, types: set) -> list[dict]:
    out = []
    if not path.exists():
        return out
    with open(path) as fh:
        for line in fh:
            if not any(f'"type":"{t}"' in line for t in types):
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") in types:
                out.append(r)
    return out


def main_checks(out: Path, camp: dict, stats: dict, rc: int) -> None:
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    pool = BENCH / "server" / "world_pool" / camp["pool"]
    n, errs = C.validate(camp, settings_keys=set(json.loads(json.dumps(list(_keys(camp))))), api_models={camp["model"]},
                         pool_worlds=WP.pool_worlds(pool))
    plan = [c["cell"] for c in C.plan_cells(n)]
    st = C.replay(led)
    check(rc == 0, f"the resumed campaign exited 0 (exit {rc})")
    # ---- every cell ok with decisions_reached
    metas = {}
    for c in C.plan_cells(n):
        e = (st.get(c["cell"]) or {}).get("last_end") or {}
        d = out / str(e.get("run_dir"))
        try:
            m = json.loads((d / "run_meta.json").read_text())
        except (OSError, ValueError):
            m = {}
        metas[c["cell"]] = (c, d, m, e)
        dec = (m.get("stop") or {}).get("decisions_at_stop") or {}
        check(e.get("status") == "done" and e.get("stop_reason") == "decisions_reached" and m.get("status") == "ok"
              and (m.get("stop") or {}).get("reason") == "decisions_reached" and len(dec) == c["k"]
              and all(v >= c["n"] for v in dec.values()) and (m.get("stop") or {}).get("count") == c["count"],
              f"{c['cell']}: ok, decisions_reached, every agent >= {c['n']} ({dec})")
        check(m.get("t_measure_start") == m.get("t_mindcraft_start") and m.get("t_measure_end") == m.get("t_stop_begin")
              and m.get("campaign", {}).get("campaign_id") == camp["campaign_id"]
              and m.get("campaign", {}).get("condition") == c["condition"],
              f"{c['cell']}: t_measure_* = t_mindcraft_start / t_stop_begin; campaign block {m.get('campaign')}")
    # ---- seeds
    pool_seeds = {}
    for w in sorted({c["world"] for c in C.plan_cells(n)}):
        pm = WP.read_world_meta(pool / w)
        pool_seeds[w] = pm["seed"]
    check(len(set(pool_seeds.values())) == len(pool_seeds) and "8675309" not in pool_seeds.values()
          and all(isinstance(s, str) for s in pool_seeds.values()), f"each pool world has its own new seed (strings) {pool_seeds}")
    for cell, (c, d, m, e) in metas.items():
        s = pool_seeds[c["world"]]
        w = m.get("world") or {}
        ss = first_records(d / "recorder" / "events.jsonl", {"stream_start"}).get("stream_start") or {}
        starts = [r for r in led if r.get("cell") == cell and r.get("event") == "start"]
        check(w.get("seed") == s and w.get("seed_reported") == s and str(ss.get("seed")) == s
              and ((m.get("conditions") or {}).get("world") or {}).get("seed") == s and w.get("seeds_agree") is True
              and w.get("sha_matches_pool") is True and all(r.get("seed") == s for r in starts),
              f"{cell}: seed {s} agrees in the pool, ledger, run_meta world/conditions, Paper and stream_start; "
              f"world sha matches the pool")
    # ---- setup applied, ring
    for cell, (c, d, m, e) in metas.items():
        req = (m.get("world_setup") or {}).get("requested") or {}
        app = (m.get("world_setup") or {}).get("applied") or {}
        gr = app.get("gamerules") or {}
        sp, rsp = app.get("spawn") or {}, req.get("spawn") or {}
        ok = (str(app.get("difficulty")).lower() == str(req.get("difficulty")).lower()
              and app.get("border", {}).get("size") == req.get("border", {}).get("size")
              and all(str(gr.get(k)).lower() == str(v).lower() for k, v in (req.get("gamerules") or {}).items())
              and sp.get("layout") == rsp.get("layout") and sp.get("radius") == rsp.get("radius")
              and not app.get("errors"))
        check(ok, f"{cell}: setup_applied matches the request (difficulty {app.get('difficulty')}, border "
                  f"{app.get('border')}, gamerules {[(k, gr.get(k)) for k in (req.get('gamerules') or {})]}, spawn "
                  f"{sp.get('layout')} r{sp.get('radius')})")
        ws = sp.get("world_spawn") or [0, 0, 0]
        slots = sp.get("slots") or []
        k = c["k"]
        r = float(rsp.get("radius", 30))
        a0 = float(rsp.get("angle0_deg", 0))
        bad = []
        for i, sl in enumerate(slots):
            ang = math.radians(a0 + 360.0 * i / k)
            ex, ez = ws[0] + r * math.cos(ang), ws[2] + r * math.sin(ang)
            px, pz = sl["pos"][0], sl["pos"][2]
            if math.hypot(px - ex, pz - ez) > 8 * math.sqrt(2) + 1.5:
                bad.append((sl.get("player"), [round(px), round(pz)], [round(ex), round(ez)]))
        joins = {}
        for j in events(d / "recorder" / "events.jsonl", {"join"}):
            pl = (j.get("player") or {}).get("name") if isinstance(j.get("player"), dict) else j.get("player")
            joins.setdefault(pl, j.get("pos"))
        slot_of = {(s.get("player") or {}).get("name") if isinstance(s.get("player"), dict) else s.get("player"): s["pos"]
                   for s in slots}
        far = [p for p, pos in joins.items() if p in slot_of and pos and
               math.hypot(pos[0] - slot_of[p][0], pos[2] - slot_of[p][2]) > 1.5]
        check(len(slots) == k and not bad and len(joins) >= k and not far,
              f"{cell}: {len(slots)} ring slots at r{r:g} around {ws} (angle0 {a0:g}), every agent joined at its slot "
              f"{bad or ''}{far or ''}")
    # ---- ledger order, kill and resume
    starts = [r for r in led if r.get("event") == "start"]
    order = list(dict.fromkeys(r["cell"] for r in starts))
    check(order == plan, f"ledger order = plan order {order}")
    crashed = [r for r in led if r.get("event") == "end" and "crashed" in str(r.get("stop_reason"))]
    batches = sorted({r.get("batch") for r in led})
    check(len(crashed) == 1 and batches == [1, 2] and crashed[0].get("run_dir")
          and (out / crashed[0]["run_dir"]).is_dir() and crashed[0].get("batch") == 2,
          f"kill and resume: one attempt closed as crashed in batch 2 and set aside ({crashed[0].get('run_dir') if crashed else None})")
    if crashed:
        cc = crashed[0]["cell"]
        atts = [(r.get("attempt"), r.get("event"), r.get("status")) for r in led if r.get("cell") == cc]
        check(atts[:2] == [(1, "start", None), (1, "end", "failed")] and atts[2:] == [(2, "start", None), (2, "end", "done")],
              f"{cc}: attempt 1 crashed, attempt 2 done from a fresh pool copy {atts}")
    for i, r in enumerate(led):
        if r.get("event") == "start":
            nxt = next((x for x in led[i + 1:] if x.get("cell") == r["cell"] and x.get("attempt") == r["attempt"]
                        and x.get("event") == "end"), None)
            if nxt is None:
                check(False, f"{r['cell']} attempt {r['attempt']} has no end record")
    # ---- key scans and gzip order
    state = json.loads((out / "state.json").read_text())
    scans = state.get("key_scans") or []
    log = (out / "kit_log.txt").read_text()
    for cell in plan:
        i_scan = log.rfind(f"key scan (after {cell} attempt")
        i_gz = log.find("gzip (keep)", i_scan if i_scan >= 0 else 0)
        i_next = log.find("### START", i_scan if i_scan >= 0 else 0)
        d = metas[cell][1]
        gz = sorted(p.name for p in d.rglob("*.gz"))
        check(i_scan >= 0 and 0 <= i_gz and (i_next < 0 or i_gz < i_next) and "events.jsonl.gz" in gz
              and (d / "recorder" / "events.jsonl").exists(),
              f"{cell}: key scan, then gzip (keep: originals stay) {gz}")
    check(all(s.get("files_with_key") == 0 for s in scans) and len(scans) >= len(plan) + 1,
          f"{len(scans)} key scans, none found the key")
    # ---- chat and the scripted commands
    pub_cmd, pub_chat, whispers, cmds, seen = [], 0, 0, {}, []
    chat_re = re.compile(r"\]: (?:\[Not Secure\] )?<agent_\d\d> ")   # offline mode: unsigned chat is "[Not Secure]"
    for cell, (c, d, m, e) in metas.items():
        for line in (d / "server_console.log").read_text(errors="replace").splitlines():
            if chat_re.search(line):
                pub_chat += 1
                if "!sendMessage(" in line or re.search(r"<agent_\d\d> .*![a-z]+[A-Z]\w*\(", line):
                    pub_cmd.append(line[-160:])
        whispers += len(events(d / "recorder" / "events.jsonl", {"whisper"}))
        for f in (d / "mindcraft").glob("agent_*.jsonl"):
            for line in open(f):
                if '"observer_seen"' in line:
                    seen.append(f"{cell}/{f.name}")
                if '"decision"' in line:
                    r = json.loads(line)
                    cmds[r.get("command")] = cmds.get(r.get("command"), 0) + 1
    check(pub_chat > 0 and not pub_cmd,
          f"no '!sendMessage(' (or any !command) text in {pub_chat} public chat lines {pub_cmd[:2]}")
    check(not seen, f"no agent logged observer_seen {seen[:3]}")
    obs = list((camp.get("recorder") or {}).get("observers") or [])
    bad_obs = [cell for cell, (c, d, m, e) in metas.items()
               if (m.get("settings_json") or {}).get("observer_names") != obs
               or ((m.get("recorder") or {}).get("config") or {}).get("observers", {}).get("names") != obs
               or "observer_names" in ((m.get("conditions") or {}).get("settings") or {})]
    check(obs and not bad_obs, f"observers {obs}: in the recorder config and the agents' SETTINGS_JSON observer_names, "
          f"not in the condition {bad_obs}")
    ids = {}
    for cell, (c, d, m, e) in metas.items():
        if c["kind"] == "cell":
            ids.setdefault(c["condition"], set()).add(m.get("condition_id"))
    check(len(ids) == 2 and all(len(v) == 2 for v in ids.values()) and len(set().union(*ids.values())) == 4,
          f"condition_ids: one per condition and world seed (the seed is part of conditions.world) {ids}")
    check(pub_chat > 0 and whispers > 0 and all(cmds.get(x, 0) > 0 for x in
          ("!sendMessage", "!givePlayer", "!putInChest", "!takeFromChest", "!craftRecipe")),
          f"the social script ran: {pub_chat} public chat lines from !sendMessage(\"all\"), {whispers} whispers recorded, "
          f"commands {dict(sorted((k, v) for k, v in cmds.items() if k))}")
    # ---- recorder
    jar = (out / "jars" / "McRec.jar")
    import hashlib
    sha = hashlib.sha256(jar.read_bytes()).hexdigest() if jar.exists() else None
    for cell, (c, d, m, e) in metas.items():
        rs = (m.get("recorder") or {}).get("counters") or {}
        marks = [x.get("label") for x in events(d / "recorder" / "events.jsonl", {"mark"})]
        check(m.get("recorder", {}).get("jar_sha256") == sha == state["campaign"]["jars"]["mcrec"]
              and rs.get("written", 0) > 0 and rs.get("dropped") == 0 and "agents_start" in marks and "stop" in marks
              and (d / "recorder" / "map_tiles.jsonl").exists() and (d / "recorder" / "mcrec_config.yml").exists(),
              f"{cell}: recorder jar {str(sha)[:12]}, {rs.get('written')} records, dropped {rs.get('dropped')}, marks {marks}")
    # ---- flashback
    fb = [m.get("flashback") or {} for _, _, m, _ in metas.values()]
    if not any(x.get("enabled") for x in fb):
        skip("Flashback files: no Flashback Server jar is installed (BENCH/recorder/third_party/flashback/SOURCE.md); "
             "run_meta flashback.enabled is false in every cell")
    else:
        sys.path.insert(0, str(BENCH / "recorder" / "third_party" / "flashback"))
        import check_replay as CR  # noqa: E402  (the replay checker next to the pinned jar; stdlib only)
        names = CR.packet_names()
        for cell, (c, d, m, e) in metas.items():
            files = sorted((d / "flashback").glob("**/*.flashback")) if (d / "flashback").is_dir() else []
            check(len(files) >= c["k"], f"{cell}: {len(files)} Flashback recording(s) in flashback/")
            res = [CR.check_file(f, names) for f in files]
            bad = [f"{Path(r['file']).name}: {'; '.join(r['problems'])[:200]}" for r in res if not r["ok"]]
            who = sorted({(r.get("metadata") or {}).get("name") for r in res} - {None})
            mf = m.get("flashback") or {}
            fs = mf.get("final_stop") or {}
            check(bool(files) and not bad and len(who) == c["k"] and mf.get("enabled") is True
                  and len(mf.get("files") or []) == len(files) and fs.get("agents") and not fs.get("unanswered"),
                  f"{cell}: every Flashback file opens as a 1.21.11 replay (check_replay.py: zip, metadata "
                  f"1.21.11/774/4671, chunk stream, no refused packet) for {who}; run_meta lists the files; the final "
                  f"stop saved every agent ({fs.get('wait_s')} s) {bad[:2]}")
    # ---- the fake API saw only the fake key
    check(stats.get("key_bad", 1) == 0 and stats.get("key_ok", 0) > 0 and stats.get("script_lines", 0) > 0,
          f"fake API: {stats.get('key_ok')} requests with the fake key, {stats.get('key_bad')} with another; "
          f"{stats.get('script_lines')} scripted replies")
    owner = (BENCH / ".paper_lock" / "owner")
    check(not owner.exists() or "campaign-mock-validate" not in owner.read_text(), "the Paper lock was released")


def _keys(camp: dict) -> set:
    """Every setting the campaign names (the kit already validated them against the frozen tree)."""
    ks = set(camp.get("base_settings") or {})
    for c in camp.get("conditions") or []:
        ks |= set(c.get("settings") or {})
    return ks


def budget_checks(out: Path, camp: dict, rc: int) -> None:
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    ends = [r for r in led if r.get("event") == "end"]
    smoke = [r for r in ends if r.get("kind") == "smoke"]
    skipped = [r for r in ends if r.get("status") == "skipped"]
    check(rc == 1, f"exit 1 (cells skipped) (exit {rc})")
    check(len(smoke) == 1 and smoke[0].get("status") == "done", f"the smoke cell ran ({[r.get('status') for r in smoke]})")
    n_cells = camp["worlds"]["from_pool"] * len(camp["conditions"])
    check(len(skipped) == n_cells and all("budget" in str(r.get("stop_reason")) and r.get("attempt") == 0 for r in skipped)
          and not [r for r in led if r.get("event") == "start" and r.get("kind") != "smoke"],
          f"the budget skipped every block after the smoke cell ({len(skipped)} cells; no start): "
          f"{skipped[0].get('stop_reason') if skipped else ''}")
    left = [r["cell"] for r in skipped if (out / "worlds" / r["cell"]).exists()]
    check(not left, f"no run folder for a skipped cell {left}")


def key_leak_checks(out: Path, camp: dict, rc: int, key: str) -> None:
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    state = json.loads((out / "state.json").read_text())
    log = (out / "kit_log.txt").read_text()
    starts = [r for r in led if r.get("event") == "start"]
    check(rc == 3, f"exit 3 (exit {rc})")
    check(bool(state.get("key_leak")) and "### API KEY FOUND ON DISK" in log,
          f"the key scan found the key in {len((state.get('key_leak') or {}).get('files') or [])} file(s)")
    check(len(starts) == 1, f"no cell started after the leak ({[r['cell'] for r in starts]})")
    check(not list(out.rglob("*.gz")), "nothing was gzipped (the scan comes first, and a hit stops the gzip)")
    check(key not in log and key not in (out / "overnight_stdout.txt").read_text(errors="replace"),
          "the key itself is not printed in the kit's log or stdout")


def main() -> int:
    scenario, out, cfile, sfile, rc = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), int(sys.argv[5])
    camp = json.loads(cfile.read_text())
    try:
        stats = json.loads(sfile.read_text())
    except (OSError, ValueError):
        stats = {}
    key = os.environ.get("CHECK_FAKE_KEY", "")
    print(f"== checks: {scenario} ({out})")
    if scenario == "main":
        main_checks(out, camp, stats, rc)
    elif scenario == "budget":
        budget_checks(out, camp, rc)
    elif scenario == "key_leak":
        key_leak_checks(out, camp, rc, key)
    else:
        sys.exit(f"unknown scenario {scenario}")
    print(f"== {scenario}: {'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}" + (f" ({len(SKIPS)} skipped)" if SKIPS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
