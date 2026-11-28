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
scenario cycle (cycle mode, 2026-11-27): the first session halts with exit 5 and a "CAMPAIGN HALTED: ...; fix, then
resume with ..." line after the killed agent; the killed world is excluded (EXCLUDED, run_meta excluded /
exclude_reason, agent_exit tripped) and kept in worlds/; the resume runs the next pool world in the excluded world's
0.05-day slot and ends with max_worlds (exit 0); the finished worlds stop at game_days_reached with the day time
advanced N x 24000 ticks since the agents started; every detector has a verdict and none tripped in them; names drawn
from common/names.json (run_meta agents with gender_cue and group, names_file_sha256 of the pinned copy, the observer
never drawn) are the in-game usernames (recorder joins, mindcraft/<name>.jsonl, bots/<name>, the recorder's name
gate); the viewer indexes the named logs; the fake API saw only the fake key.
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


def thinking_counts(d: Path) -> dict:
    """Decisions with the (mock) thinking summary: decision.thinking / thinking_chars, and llm_call.thinking_text of
    the memory-summary calls (the mock server answers display "summarized" with "Mock thinking summary (...)")."""
    out = {"decisions": 0, "with_thinking": 0, "chars_ok": 0, "summary_calls_with_text": 0}
    for f in (d / "mindcraft").glob("*.jsonl"):
        if f.name == "mindcraft_main.jsonl":
            continue
        for line in open(f, errors="replace"):
            if '"decision"' not in line and '"thinking_text"' not in line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("event") == "decision":
                out["decisions"] += 1
                th = r.get("thinking")
                if isinstance(th, str) and th.startswith("Mock thinking summary"):
                    out["with_thinking"] += 1
                    if r.get("thinking_chars") == len(th):
                        out["chars_ok"] += 1
            elif r.get("event") == "llm_call" and str(r.get("thinking_text") or "").startswith("Mock thinking summary"):
                out["summary_calls_with_text"] += 1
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
    for cell, (c, d, m, e) in metas.items():
        tc = thinking_counts(d)
        check(tc["decisions"] > 0 and tc["with_thinking"] > 0 and tc["chars_ok"] == tc["with_thinking"],
              f"{cell}: decisions carry the thinking summary (decision.thinking / thinking_chars) {tc}")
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


def cycle_checks(out: Path, camp: dict, stats: dict, rc: int) -> None:
    import hashlib
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    try:
        rc1 = int((out / "exit_code_first.txt").read_text().strip())
    except (OSError, ValueError):
        rc1 = None
    so1 = (out / "overnight_stdout.txt").read_text(errors="replace")
    so2 = (out / "overnight_stdout_resume.txt").read_text(errors="replace") if (out / "overnight_stdout_resume.txt").exists() else ""
    log = (out / "kit_log.txt").read_text(errors="replace")
    check(rc1 == 5 and rc == 0, f"first session exit 5 (halted), the resume exit 0 (rc {rc1}, {rc})")
    halt = [ln for ln in so1.splitlines() if ln.startswith("CAMPAIGN HALTED: ")]
    check(len(halt) == 1 and "fix, then resume with" in halt[0] and "--resume" in halt[0] and "agent_exit" in halt[0],
          f"the halt line: {halt[0][:220] if halt else None}")
    check("macOS notification shown" in log, "the macOS notification was shown (osascript)")
    starts = [r for r in led if r.get("event") == "start"]
    ends = [r for r in led if r.get("event") == "end"]
    pool = BENCH / "server" / "world_pool" / camp["pool"]
    pw = WP.pool_worlds(pool)
    check([r["world_id"] for r in starts] == pw[:3] and [r.get("length_days") for r in starts] == [0.03, 0.05, 0.05]
          and [r.get("slot") for r in starts] == [0, 1, 1],
          f"worlds in pool order {[r['world_id'] for r in starts]}, lengths {[r.get('length_days') for r in starts]}, "
          f"slots {[r.get('slot') for r in starts]}: the excluded world's 0.05-day slot went to the next pool world")
    check([r.get("status") for r in ends] == ["done", "excluded", "done"] and sorted({r.get("batch") for r in led
                                                                                     if r.get("batch")}) == [1, 2],
          f"ledger: done, excluded, done over batches 1 and 2 {[r.get('status') for r in ends]}")
    hl = [r for r in led if r.get("event") == "halt"]
    ce = [r for r in led if r.get("event") == "campaign_end"]
    check(len(hl) == 1 and hl[0].get("batch") == 1 and len(ce) == 1 and ce[0].get("reason") == "max_worlds"
          and ce[0].get("done") == 2 and ce[0].get("excluded") == 1,
          f"a halt record in batch 1, a campaign_end (max_worlds, 2 done, 1 excluded) {[r.get('reason') for r in hl + ce]}")
    ex = ends[1] if len(ends) > 1 else {}
    exd = out / str(ex.get("run_dir"))
    try:
        exm = json.loads((exd / "run_meta.json").read_text())
    except (OSError, ValueError):
        exm = {}
    check(ex.get("run_dir") == f"worlds/{ex.get('cell')}" and (exd / "EXCLUDED").exists() and exm.get("excluded") is True
          and "agent_exit" in str(exm.get("exclude_reason")) and str(exm.get("status", "")).startswith("error: agent_exit")
          and (exm.get("stop") or {}).get("reason") == "agent_exit"
          and ((exm.get("halt") or {}).get("verdicts") or {}).get("agent_exit", {}).get("verdict") == "tripped"
          and "agent_exit" in str(ex.get("exclude_reason")),
          f"{ex.get('cell')}: kept in worlds/, EXCLUDED marker, run_meta excluded true, exclude_reason "
          f"'{str(exm.get('exclude_reason'))[:120]}'")
    killed = (out / "killed.txt").read_text() if (out / "killed.txt").exists() else ""
    check("kill -9 agent process" in killed and ex.get("cell", "?") in killed, f"the kill was in the excluded world: {killed.strip()[:160]}")
    cnt = ((exm.get("halt") or {}).get("counts") or {})
    check(cnt.get("agent_exits", 0) >= 1, f"the excluded world saw the agent process exit {cnt}")
    pinned = out / "names.json"
    names_sha = hashlib.sha256(pinned.read_bytes()).hexdigest() if pinned.exists() else None
    src_sha = hashlib.sha256((BENCH / "common" / "names.json").read_bytes()).hexdigest()
    entries = {e["name"]: e for e in json.loads((BENCH / "common" / "names.json").read_text())["names"]}
    obs = [o.lower() for o in (camp.get("recorder") or {}).get("observers") or []]
    sys.path.insert(0, str(BENCH / "viewer"))
    import recindex  # noqa: E402
    for r in ends:
        d = out / str(r.get("run_dir"))
        try:
            m = json.loads((d / "run_meta.json").read_text())
        except (OSError, ValueError):
            m = {}
        cell = r.get("cell")
        ag = m.get("agents") or []
        nm = [a.get("name") for a in ag]
        check(len(ag) == 2 and [a.get("slot") for a in ag] == ["a01", "a02"] and all(n in entries for n in nm)
              and all(a.get("gender_cue") == entries[a["name"]]["gender_cue"] and a.get("group") == entries[a["name"]]["group"]
                      for a in ag if a.get("name") in entries)
              and not any(n.lower() in obs for n in nm) and m.get("names_file_sha256") == names_sha == src_sha
              and (m.get("names_draw") or {}).get("method") == "secrets.SystemRandom().sample"
              and r.get("agents") == nm,
              f"{cell}: names {nm} drawn from common/names.json (metadata, pinned sha {str(names_sha)[:12]}, no observer)")
        joins = {(j.get("player") or {}).get("name") for j in events(d / "recorder" / "events.jsonl", {"join"})
                 if not j.get("observer")}
        rc_cfg = ((m.get("recorder") or {}).get("config") or {}).get("players") or {}
        prof = [json.loads((d / "profiles_named" / f"agent_{i:02d}.json").read_text()).get("name") for i in (1, 2)] \
            if (d / "profiles_named").is_dir() else []
        logs = sorted(p.stem for p in (d / "mindcraft").glob("*.jsonl") if p.name != "mindcraft_main.jsonl")
        bots = sorted(p.name for p in (d / "bots").iterdir()) if (d / "bots").is_dir() else []
        vsrc = sorted(recindex.source_files(d)["agents"])
        check(joins >= set(nm) and rc_cfg.get("agents") == nm and prof == nm and logs == sorted(nm)
              and bots == sorted(nm) and vsrc == sorted(nm)
              and rc_cfg.get("allow_regex") == "^(?:" + "|".join(re.escape(x) for x in nm) + ")$",
              f"{cell}: the names are the in-game usernames (joins {sorted(joins)}), the recorder's agents, "
              f"profiles_named, mindcraft/<name>.jsonl {logs}, bots/ {bots}, the viewer's index {vsrc}")
        if r.get("status") != "done":
            continue
        st = m.get("stop") or {}
        adv = (st.get("day_time_at_stop") or 0) - (st.get("day_time_at_start") or 0)
        need = float(r.get("length_days") or 0) * 24000
        check(m.get("status") == "ok" and st.get("rule") == "game_days" and st.get("reason") == "game_days_reached"
              and st.get("n") == r.get("length_days") and adv >= need and adv < need + 24000
              and isinstance(st.get("game_time_at_start"), int) and st.get("game_time_at_stop", 0) > st["game_time_at_start"]
              and st.get("wall_s") and st.get("wall_s") < st.get("max_wall_s"),
              f"{cell}: ok at game_days_reached: day time {st.get('day_time_at_start')} -> {st.get('day_time_at_stop')} "
              f"(+{adv} >= {need:g} ticks), game time {st.get('game_time_at_start')} -> {st.get('game_time_at_stop')}, "
              f"{st.get('wall_s')} s of {st.get('max_wall_s')} s")
        v = (m.get("halt") or {}).get("verdicts") or {}
        bad = {k: x.get("detail") for k, x in v.items() if x.get("verdict") == "tripped"}
        check((m.get("halt") or {}).get("enforced") is True and len(v) == 13 and not bad
              and all(v[k]["verdict"] == "ok" for k in ("paper_exit", "paper_freeze", "mindcraft_exit", "agent_exit",
                                                         "recorder_write_error", "llm_failing", "slept", "disk")),
              f"{cell}: every detector has a verdict, none tripped "
              f"({ {k: x.get('verdict') for k, x in v.items()} })")
        con = (d / "server_console.log").read_text(errors="replace")
        check(con.count("The time is ") >= 6, f"{cell}: the console clock ran ({con.count('The time is ')} replies)")
        dec = st.get("decisions_at_stop") or {}
        check(sorted(dec) == sorted(nm) and all(x > 0 for x in dec.values()), f"{cell}: decisions counted per name {dec}")
        tc = thinking_counts(d)
        check(tc["decisions"] > 0 and tc["with_thinking"] > 0 and tc["chars_ok"] == tc["with_thinking"],
              f"{cell}: decisions carry the thinking summary (decision.thinking / thinking_chars) {tc}")
    check(stats.get("key_bad", 1) == 0 and stats.get("key_ok", 0) > 0, f"fake API: only the fake key ({stats.get('key_ok')} requests)")
    owner = (BENCH / ".paper_lock" / "owner")
    check(not owner.exists() or "campaign-mock-validate" not in owner.read_text(), "the Paper lock was released")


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
    elif scenario == "cycle":
        cycle_checks(out, camp, stats, rc)
    else:
        sys.exit(f"unknown scenario {scenario}")
    print(f"== {scenario}: {'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}" + (f" ({len(SKIPS)} skipped)" if SKIPS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
