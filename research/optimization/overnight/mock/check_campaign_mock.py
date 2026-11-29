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
scenario parallel (2026-11-28, parallel.worlds 2): two worlds run at once in runner slots 1 and 2 (own ports, Paper
copy, tree copy, recorder output); one agent of the slot-1 world is killed: that world is excluded (agent_exit), the
other is stopped within seconds and excluded as stopped_by_halt (not an error; the policy in the ledger and the halt
record); exit 5 with the halt line naming only the failed world; the resume runs the two freed cycle slots on the next
pool worlds at once and ends with max_worlds (exit 0). Every record (run_meta, configs, kit_step, state, ledger, logs,
stdout) is free of the home folder; the recorder's output.dir is relative and the events landed in the run folder;
the observer came from the observers file; the Paper lock was released.
scenario capacity (--plan capacity, ramp W=1,2): the cost estimate is printed before anything starts; step W=1 runs one
world, W=2 two at once; every world has TPS, decisions per agent-hour, latency and cost; the machine samples, the
capacity_step records, capacity_end and capacity_summary.md; nothing excluded; what the default rules would say about
the mock's numbers (information only: the mock machine is under memory pressure).
every scenario (2026-11-28 night, QUESTIONS.md Q76a): each world's API traffic went through its relay: relay.jsonl
with relay_start (the world's agents) and relay_stop, every forwarded request under one of the world's agents with a
purpose, the fake key nowhere in it, no refusal (but the code scenario's probes), and the fake API saw only what the
relays forwarded (within the requests of a killed world).
scenario code (Q76): cycle mode, one world with code writing and the OS sandbox on: it ends ok (nothing excluded, no
agent restart, no detector tripped); each agent's "loop forever" code was stopped by the loop guard after about 2 s
(attempt 1: guard reason loop, the error text) and the retry ran; its connects to an outside host and to the fake API's
own port were refused (EPERM) and logged as sandbox_denied; the sandbox records say no 443, no DNS, the relay port
allowed; the live relay refused the script's two probes (401 relay_refused); run_meta.code_safety counts them; the kit
logged the sandbox walls (a notification, not an error). Saved code (2026-11-28, Q78), per agent: the world started with
none (saved_code_loaded); !saveCode kept the "collect 2 logs" code with its code_id (code_saved with the full source);
!runSavedCode ran it without a coding request (a code record with saved_name, no prompt); new !writeCode code called it
(saved_calls depth 1) after the coding prompt listed it; that code was saved with its task as the description and run
by command (saved code calling saved code, depth 2), then deleted (code_deleted); the conversation prompts showed the
list; bots/<name>/memory.json at the end holds collectLogs only.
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
          ("!sendMessage", "!dropItem", "!moveToContainerAt", "!moveFromContainerAt", "!craftRecipe")),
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


def relay_checks(out: Path, stats: dict, label: str, expect_refused: int = 0) -> None:
    """Every world (worlds/*, _set_aside/*) that made API calls has a relay log: relay_start with its agents, every
    forwarded request under one of them with a purpose, no fake key, no refusals (expect_refused: the code scenario's
    probes); the fake API saw what the relays forwarded."""
    key = os.environ.get("CHECK_FAKE_KEY", "")
    runs = [d for pat in ("worlds/*", "_set_aside/*") for d in sorted(out.glob(pat)) if (d / "mindcraft").is_dir()]
    fwd_total, refused_total, bad = 0, 0, []
    for d in runs:
        calls = 0   # successful model calls the agents logged (each one is a response the relay forwarded)
        for f in (d / "mindcraft").glob("*.jsonl"):
            calls += sum(1 for line in open(f, errors="replace") if '"llm_call"' in line and '"ok":true' in line)
        rl = d / "relay.jsonl"
        if not calls and not rl.exists():
            continue
        if not rl.exists():
            bad.append(f"{d.name}: {calls} successful llm_call records but no relay.jsonl")
            continue
        text = rl.read_text(errors="replace")
        recs = [json.loads(x) for x in text.splitlines() if x.strip()]
        start = next((r for r in recs if r.get("event") == "relay_start"), None)
        rel = [r for r in recs if r.get("event") == "relay"]
        agents = set((start or {}).get("agents") or [])
        fwd = [r for r in rel if r.get("forwarded")]
        refused = [r for r in rel if r.get("refused")]
        fwd_total += len(fwd)
        refused_total += len(refused)
        if key and key in text:
            bad.append(f"{d.name}: the fake key is in relay.jsonl")
        if start is None or not agents or (start.get("upstream") or "").find("mock") < 0:
            bad.append(f"{d.name}: no relay_start with agents and the mock upstream")
        if any(r.get("agent") not in agents for r in fwd):
            bad.append(f"{d.name}: a forwarded request without one of the world's agents")
        if any(not r.get("purpose") for r in fwd):
            bad.append(f"{d.name}: a forwarded request without a purpose")
        if not fwd or calls > len(fwd) + 2:
            bad.append(f"{d.name}: {calls} successful llm_call records but {len(fwd)} forwarded requests")
    check(not bad and runs, f"{label}: every world's API calls went through its relay ({len(runs)} run folders, "
          f"{fwd_total} forwarded requests) {bad[:4]}")
    check(refused_total == expect_refused, f"{label}: relay refusals {refused_total} (expected {expect_refused})")
    ok = stats.get("key_ok", 0)
    check(0 < fwd_total <= ok and ok - fwd_total <= max(10, ok // 50),
          f"{label}: the fake API saw what the relays forwarded ({ok} requests with the fake key, {fwd_total} forwarded)")


def code_checks(out: Path, camp: dict, stats: dict, rc: int) -> None:
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    ends = [r for r in led if r.get("event") == "end"]
    ce = [r for r in led if r.get("event") == "campaign_end"]
    check(rc == 0 and len(ends) == 1 and ends[0].get("status") == "done" and ce and ce[0].get("reason") == "max_worlds",
          f"exit 0, the one world done, campaign_end max_worlds (rc {rc}, {[r.get('status') for r in ends]})")
    if not ends:
        return
    d = out / str(ends[0].get("run_dir"))
    try:
        m = json.loads((d / "run_meta.json").read_text())
    except (OSError, ValueError):
        m = {}
    v = (m.get("halt") or {}).get("verdicts") or {}
    bad = {k: x.get("detail") for k, x in v.items() if x.get("verdict") == "tripped"}
    check(m.get("status") == "ok" and not m.get("excluded") and not (d / "EXCLUDED").exists() and not bad
          and v.get("agent_exit", {}).get("verdict") == "ok",
          f"{d.name}: ok, not excluded, no detector tripped (agent_exit {v.get('agent_exit', {}).get('verdict')}) {bad}")
    names = [a.get("name") for a in m.get("agents") or []]
    recs = {}
    for nm in names:
        f = d / "mindcraft" / f"{nm}.jsonl"
        recs[nm] = [json.loads(x) for x in open(f, errors="replace") if x.strip()] if f.exists() else []
    main_recs = [json.loads(x) for x in open(d / "mindcraft" / "mindcraft_main.jsonl", errors="replace") if x.strip()] \
        if (d / "mindcraft" / "mindcraft_main.jsonl").exists() else []
    restarts = [r for r in main_recs if str(r.get("event", "")).startswith("agent_process_")]
    check(len(names) == 2 and not restarts, f"{d.name}: two agents {names}, no agent process exit or restart {len(restarts)}")
    rel = [json.loads(x) for x in open(d / "relay.jsonl")] if (d / "relay.jsonl").exists() else []
    rport = next((r.get("port") for r in rel if r.get("event") == "relay_start"), None)
    sbx = [r for r in main_recs if r.get("event") == "os_sandbox"]
    check(len(sbx) >= 2 and all(r.get("https_any_host") is False and r.get("dns") is False and r.get("relay_port") == rport
                                and rport in (r.get("ports") or []) and "443" not in (r.get("profile") or "")
                                and "mDNSResponder" not in (r.get("profile") or "") for r in sbx),
          f"{d.name}: every agent ran under the OS sandbox: no outbound 443, no DNS, the relay port {rport} allowed "
          f"({len(sbx)} os_sandbox records, ports {[r.get('ports') for r in sbx][:2]})")
    api_port = None
    for nm in names:
        code = [r for r in recs[nm] if r.get("event") == "code"]
        by_task = {}
        for r in code:
            by_task.setdefault(r.get("task"), r)
        lf = by_task.get("loop forever") or {}
        at = lf.get("attempts") or [{}]
        g = at[0].get("guard") or {}
        check(g.get("reason") == "loop" and 1.5 <= float(g.get("no_wait_s") or 0) < 5
              and "The code stopped: a loop ran for" in str(at[0].get("error")) and len(at) == 2 and at[1].get("ok")
              and lf.get("guard_fired") == 1 and lf.get("ok"),
              f"{nm}: the loop that never waits was stopped by the loop guard after {g.get('no_wait_s')} s "
              f"({str(at[0].get('error'))[:90]}); the retry ran")
        outside = by_task.get("connect to 192.0.2.1:443") or {}
        oat = (outside.get("attempts") or [{}])[0]
        probe = next((r for t, r in by_task.items() if str(t).startswith("connect to 127.0.0.1:")), {})
        pat = (probe.get("attempts") or [{}])[0]
        api_port = str(probe.get("task", "")).rsplit(":", 1)[-1] or api_port
        check("connect: error EPERM" in str(oat.get("output")) and oat.get("sandbox_denied") == "EPERM"
              and "connect: error EPERM" in str(pat.get("output")) and pat.get("sandbox_denied") == "EPERM",
              f"{nm}: connects to an outside host (192.0.2.1:443) and to the fake API's own port ({probe.get('task')}) "
              f"refused by the sandbox: {str(oat.get('output'))[-40:]!r} / {str(pat.get('output'))[-40:]!r}")
        sd = [r for r in recs[nm] if r.get("event") == "sandbox_denied"]
        check(len([r for r in sd if r.get("source") == "code" and r.get("marker") == "EPERM"]) >= 2,
              f"{nm}: sandbox_denied records ({len(sd)}: {[(r.get('task'), r.get('marker')) for r in sd][:4]})")
    probe_txt = (out / "relay_probe.txt").read_text() if (out / "relay_probe.txt").exists() else ""
    p1 = json.loads((out / "relay_probe_1.json").read_text()) if (out / "relay_probe_1.json").exists() else {}
    check("no token -> 401, made-up token -> 401" in probe_txt and (p1.get("error") or {}).get("type") == "relay_refused",
          f"the live relay refused requests without a valid token: {probe_txt.strip()}")
    refused = [r for r in rel if r.get("event") == "relay" and r.get("refused")]
    check(len(refused) == 2 and all(r.get("agent") is None and r.get("status") == 401 for r in refused),
          f"relay.jsonl: the two probes refused, no agent named ({[(r.get('status'), r.get('refused')) for r in refused]})")
    cs = m.get("code_safety") or {}
    n_sd = sum(1 for nm in names for r in recs[nm] if r.get("event") == "sandbox_denied")
    check(cs.get("sandbox_denied") == n_sd and (cs.get("relay") or {}).get("refused") == 2
          and (cs.get("relay") or {}).get("requests") == len([r for r in rel if r.get("event") == "relay"]),
          f"run_meta.code_safety counts them {cs}")
    log = (out / "kit_log.txt").read_text(errors="replace")
    check("sandbox wall hit(s) by agent code" in log and "not an error, the world goes on" in log
          and "sandbox notification shown" in log,
          "the kit logged the sandbox walls and showed a notification (not an error)")
    for nm in names:
        saved_code_checks(d, nm, recs[nm])
    cscr = stats.get("code_scripts") or {}
    check(cscr.get("loop_forever", 0) >= 2 and cscr.get("loop_fixed", 0) >= 2 and cscr.get("connect", 0) >= 4,
          f"fake API: the code script ran for both agents {cscr}")
    # every coding request for "collect 2 logs" is an attempt of a !writeCode record: !runSavedCode asked for none
    n_collect = sum(len(r.get("attempts") or []) for nm in names for r in recs[nm]
                    if r.get("event") == "code" and r.get("task") == "collect 2 logs" and r.get("saved_name") is None)
    check(cscr.get("collect_logs") == n_collect >= 2 and cscr.get("saved_compose", 0) >= 2 and not cscr.get("saved_not_listed")
          and stats.get("coding_saved_lists", 0) >= 2 and stats.get("saved_list_turns", 0) >= 4,
          f"fake API: coding requests only for !writeCode (collect_logs {cscr.get('collect_logs')} = {n_collect} attempts, none for "
          f"!runSavedCode); the coding prompt listed the saved code ({stats.get('coding_saved_lists')} requests, "
          f"saved_compose {cscr.get('saved_compose')}); conversation prompts showed the list "
          f"({stats.get('saved_list_turns')} requests)")
    check(stats.get("key_bad", 1) == 0 and stats.get("key_ok", 0) > 0, f"fake API: only the fake key ({stats.get('key_ok')} requests)")
    relay_checks(out, stats, "code", expect_refused=2)


def saved_code_checks(d: Path, nm: str, recs: list) -> None:
    """Q78 saved code in the code scenario, for one agent (see the module doc)."""
    code = [r for r in recs if r.get("event") == "code"]
    by = lambda pred: next((r for r in code if pred(r)), {})  # noqa: E731
    w = by(lambda r: r.get("task") == "collect 2 logs" and r.get("saved_name") is None)
    comp_task = "call saved code collectLogs and count the oak logs"
    comp = by(lambda r: r.get("task") == comp_task and r.get("saved_name") is None)
    run1 = by(lambda r: r.get("saved_name") == "collectLogs")
    run2 = by(lambda r: r.get("saved_name") == "collectAndCount")
    saved = [r for r in recs if r.get("event") == "code_saved"]
    deleted = [r for r in recs if r.get("event") == "code_deleted"]
    loaded = [r for r in recs if r.get("event") == "saved_code_loaded"]
    w_code = next((a.get("code") for a in w.get("attempts") or [] if a.get("ok")), None)
    check(len(loaded) == 1 and loaded[0].get("n_saved") == 0 and loaded[0].get("load_mem") is False,
          f"{nm}: the world started with no saved code ({[(r.get('n_saved'), r.get('load_mem')) for r in loaded]})")
    s1 = saved[0] if saved else {}
    check(w.get("ok") and w.get("code_id") and [r.get("name") for r in saved] == ["collectLogs", "collectAndCount"]
          and s1.get("source_code_id") == w.get("code_id") and s1.get("code") == w_code and s1.get("code_chars") == len(w_code or "")
          and s1.get("description") == "collect 2 oak logs and log the count" and s1.get("description_from_task") is False
          and s1.get("replaced") is False,
          f"{nm}: !saveCode kept the 'collect 2 logs' code (code_id {w.get('code_id')}) with its full source "
          f"({[(r.get('name'), r.get('source_code_id'), r.get('code_chars')) for r in saved]})")
    a1 = (run1.get("attempts") or [{}])[0]
    check(run1.get("ok") and run1.get("saved_code_id") == w.get("code_id") and run1.get("prompt_sha256") is None
          and run1.get("n_attempts") == 1 and a1.get("llm_s") is None and a1.get("code") == w_code
          and "oak_log:" in str(a1.get("output")) and str(run1.get("result", "")).startswith("Code that ran:"),
          f"{nm}: !runSavedCode ran it without a coding request (code record saved_name collectLogs, "
          f"output {str(a1.get('output'))[-60:]!r})")
    ca = next((a for a in comp.get("attempts") or [] if a.get("ok")), {})
    calls = [(c.get("name"), c.get("depth"), c.get("ok")) for c in ca.get("saved_calls") or []]
    check(comp.get("ok") and calls == [("collectLogs", 1, True)] and "saved collectLogs: oak_log" in str(ca.get("output")),
          f"{nm}: new !writeCode code called the saved code ({calls}, output {str(ca.get('output'))[-70:]!r})")
    s2 = saved[1] if len(saved) > 1 else {}
    a2 = (run2.get("attempts") or [{}])[0]
    calls2 = [(c.get("name"), c.get("depth"), c.get("ok")) for c in a2.get("saved_calls") or []]
    check(s2.get("source_code_id") == comp.get("code_id") and s2.get("description") == comp_task
          and s2.get("description_from_task") is True and run2.get("ok") and calls2 == [("collectLogs", 2, True)]
          and "saved collectLogs: oak_log" in str(a2.get("output")),
          f"{nm}: the composed code was saved (description = its task) and run by command: saved code calling saved "
          f"code {calls2}")
    check(len(deleted) == 1 and deleted[0].get("name") == "collectAndCount" and deleted[0].get("source_code_id") == comp.get("code_id")
          and deleted[0].get("n_saved") == 1,
          f"{nm}: !deleteSavedCode removed it (code_deleted {[(r.get('name'), r.get('n_saved')) for r in deleted]})")
    mem = d / "bots" / nm / "memory.json"
    try:
        sc = (json.loads(mem.read_text()).get("saved_code") or {})
    except (OSError, ValueError):
        sc = {}
    check([p.get("name") for p in sc.get("programs") or []] == ["collectLogs"]
          and (sc.get("programs") or [{}])[0].get("code") == w_code,
          f"{nm}: bots/{nm}/memory.json keeps the saved code ({[p.get('name') for p in sc.get('programs') or []]})")
    dec = [r for r in recs if r.get("event") == "decision"
           and r.get("command") in ("!saveCode", "!runSavedCode", "!deleteSavedCode")]
    check(len(dec) >= 5 and not any(r.get("parse_error") for r in dec),
          f"{nm}: the saved-code commands parsed ({len(dec)} decisions)")


def home_audit(out: Path, label: str) -> None:
    """No home folder in the kit's records and logs of a run (relpaths; research/PUBLIC_RELEASE.md audit). The
    recorder plugin's own stream_start.config_path (Java getAbsolutePath) is reported, not failed (recorder builder)."""
    sys.path.insert(0, str(BENCH / "common"))
    import relpaths as RP
    home = str(Path.home())
    bad: list[str] = []
    plugin_only: list[str] = []
    skip_dirs = {"tree", "server_work", "world_final", "bots", "slots", "jars", "_set_aside", "profiles_used",
                 "profiles_named", "flashback", "tree_info", "checks", "node_modules"}
    for f in sorted(out.rglob("*")):
        if not f.is_file() or set(f.relative_to(out).parts[:-1]) & skip_dirs or f.suffix in (".gz", ".jar", ".flashback") \
                or f.name == "checks.txt":   # this checker's own output (being written now)
            continue
        if f.stat().st_size > 50 << 20:
            continue
        try:
            txt = f.read_text(errors="replace")
        except OSError:
            continue
        if home not in txt:
            continue
        if f.name == "events.jsonl":
            lines = [ln for ln in txt.splitlines() if home in ln]
            if all('"stream_start"' in ln for ln in lines):
                plugin_only.append(str(f.relative_to(out)))
                continue
        if f.name in ("server_console.log", "mindcraft_console.log", "mock_api_console.log"):
            plugin_only.append(str(f.relative_to(out)) + " (third-party output)")
            continue
        bad.append(str(f.relative_to(out)))
    check(not bad, f"{label}: no home folder in the kit's records and logs ({len(bad)} file(s): {bad[:6]})")
    if plugin_only:
        print(f"  info {label}: the home folder is still in {len(plugin_only)} file(s) written by others: "
              f"{plugin_only[:4]} (McRec stream_start.config_path / third-party console output)")
    for m in sorted(out.glob("worlds/*/run_meta.json")):
        try:
            hp = RP.home_paths(json.loads(m.read_text()))
        except ValueError:
            hp = [("parse", "error")]
        if hp:
            check(False, f"{m.parent.name}: run_meta.json fields with the home folder {hp[:3]}")


def _world_meta(out: Path, run_dir: str | None) -> dict:
    try:
        return json.loads((out / str(run_dir) / "run_meta.json").read_text())
    except (OSError, ValueError):
        return {}


def _overlap(recs: list[dict], a: str, b: str, batch: int) -> bool:
    """Both cells started before either ended (in ledger order)."""
    idx = {(r.get("cell"), r.get("event")): i for i, r in enumerate(recs) if r.get("batch") == batch}
    try:
        return max(idx[(a, "start")], idx[(b, "start")]) < min(idx[(a, "end")], idx[(b, "end")])
    except KeyError:
        return False


def parallel_checks(out: Path, camp: dict, stats: dict, rc: int) -> None:
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    try:
        rc1 = int((out / "exit_code_first.txt").read_text().strip())
    except (OSError, ValueError):
        rc1 = None
    so1 = (out / "overnight_stdout.txt").read_text(errors="replace")
    killed = (out / "killed.txt").read_text() if (out / "killed.txt").exists() else ""
    check(rc1 == 5 and rc == 0, f"first session exit 5 (halted), the resume exit 0 (rc {rc1}, {rc})")
    starts1 = [r for r in led if r.get("event") == "start" and r.get("batch") == 1]
    ends1 = [r for r in led if r.get("event") == "end" and r.get("batch") == 1]
    check(len(starts1) == 2 and sorted(r.get("runner_slot") for r in starts1) == [1, 2]
          and len({r.get("mc_port") for r in starts1}) == 2 and len({r.get("mindserver_port") for r in starts1}) == 2
          and [r.get("slot") for r in starts1] == [0, 1] and all(r.get("parallel_worlds") == 2 for r in starts1)
          and _overlap(led, starts1[0]["cell"], starts1[1]["cell"], 1),
          f"batch 1: two worlds at once in runner slots 1 and 2 with their own ports "
          f"{[(r.get('cell'), r.get('runner_slot'), r.get('mc_port'), r.get('mindserver_port')) for r in starts1]}")
    by = {r["cell"]: r for r in ends1}
    err = [r for r in ends1 if r.get("status") == "excluded" and not r.get("stopped_by_halt")]
    sbh = [r for r in ends1 if r.get("stopped_by_halt")]
    check(len(err) == 1 and len(sbh) == 1 and err[0].get("runner_slot") == 1 and "agent_exit" in str(err[0].get("exclude_reason"))
          and err[0]["cell"] in killed,
          f"the killed world (runner slot 1) is excluded for agent_exit: {[(r['cell'], r.get('exclude_reason', '')[:80]) for r in err]}")
    if sbh:
        s0 = sbh[0]
        m = _world_meta(out, s0.get("run_dir"))
        check(s0.get("status") == "excluded" and s0.get("stop_reason") == "stopped_by_halt"
              and s0.get("exclusion_policy") == C.STOPPED_BY_HALT_POLICY and err and err[0]["cell"] in str(s0.get("halted_by"))
              and m.get("status") == "stopped: stopped_by_halt" and m.get("excluded") is True
              and str(m.get("exclude_reason", "")).startswith("stopped_by_halt") and not C.tripped(m)
              and (out / str(s0.get("run_dir")) / "EXCLUDED").exists(),
              f"{s0['cell']}: stopped because the other world failed: excluded as stopped_by_halt (no detector of its own "
              f"tripped; the policy recorded) {s0.get('halted_by', '')[:100]}")
        me = _world_meta(out, err[0].get("run_dir")) if err else {}
        t_err = ((me.get("halt") or {}).get("verdicts") or {}).get("agent_exit", {}).get("t")
        t_sbh = m.get("t_stop_begin")
        check(isinstance(t_err, (int, float)) and isinstance(t_sbh, (int, float)) and 0 <= t_sbh - t_err < 30,
              f"the other world stopped {None if not (t_err and t_sbh) else round(t_sbh - t_err, 1)} s after the trip "
              "(the HALT_TRIP line, not the failed world's whole shutdown)")
    hl = [r for r in led if r.get("event") == "halt"]
    check(len(hl) == 1 and hl[0].get("halted_by") == (err[0]["cell"] if err else None)
          and hl[0].get("stopped_by_halt") == [r["cell"] for r in sbh]
          and hl[0].get("stopped_by_halt_policy") == C.STOPPED_BY_HALT_POLICY and hl[0].get("parallel_worlds") == 2,
          f"the halt record: halted_by, stopped_by_halt, the policy {[(r.get('halted_by'), r.get('stopped_by_halt')) for r in hl]}")
    halt_lines = [ln for ln in so1.splitlines() if ln.startswith("CAMPAIGN HALTED: ")]
    check(len(halt_lines) == 1 and err and err[0]["cell"] in halt_lines[0] and (sbh and sbh[0]["cell"] not in halt_lines[0])
          and "agent_exit" in halt_lines[0] and str(Path.home()) not in halt_lines[0] and "--resume" in halt_lines[0],
          f"the halt line names only the failed world, no home folder: {halt_lines[0][:200] if halt_lines else None}")
    starts2 = [r for r in led if r.get("event") == "start" and r.get("batch") == 2]
    ends2 = [r for r in led if r.get("event") == "end" and r.get("batch") == 2]
    pw = WP.pool_worlds(BENCH / "server" / "world_pool" / camp["pool"])
    check([(r.get("world_id"), r.get("slot")) for r in starts2] == [(pw[2], 0), (pw[3], 1)]
          and [r.get("length_days") for r in starts2] == camp["lengths_cycle"][:2]
          and all(r.get("status") == "done" for r in ends2) and len(ends2) == 2
          and _overlap(led, starts2[0]["cell"], starts2[1]["cell"], 2),
          f"resume: the freed cycle slots 0 and 1 go to {pw[2:4]} at once, both done "
          f"{[(r.get('world_id'), r.get('slot'), r.get('status')) for r in starts2 + ends2]}")
    ce = [r for r in led if r.get("event") == "campaign_end"]
    check(len(ce) == 1 and ce[0].get("reason") == "max_worlds" and ce[0].get("done") == 2 and ce[0].get("excluded") == 2,
          f"campaign_end max_worlds: 2 done, 2 excluded {[(r.get('reason'), r.get('done'), r.get('excluded')) for r in ce]}")
    obs = json.loads((out / "observers.json").read_text()).get("observers")
    for r in ends1 + ends2:
        m = _world_meta(out, r.get("run_dir"))
        d = out / str(r.get("run_dir"))
        rc_ = (m.get("recorder") or {})
        od = ((rc_.get("config") or {}).get("output") or {}).get("dir") or ""
        sd = ((m.get("config_snapshot") or {}).get("server") or {}).get("properties", {}).get("server-port")
        check(not od.startswith("/") and rc_.get("config_path") == "recorder/mcrec_config.yml"
              and (d / "recorder" / "events.jsonl").exists() and not str(m.get("plan", {}).get("world", "/")).startswith("/")
              and str(sd) == str(next(x.get("mc_port") for x in starts1 + starts2 if x["cell"] == r["cell"]))
              and (m.get("settings_json") or {}).get("observer_names") == obs
              and obs[0] in (((rc_.get("config") or {}).get("observers") or {}).get("names") or [])
              and (m.get("world") or {}).get("seeds_agree") is True,
              f"{r['cell']}: recorder output.dir relative ({od}), events in the run folder, plan.world relative, "
              f"Paper on its slot's port {sd}, the observer {obs} from the observers file, seeds agree")
    sj = json.loads((out / "slots.json").read_text()) if (out / "slots.json").exists() else {}
    check(sj.get("worlds_at_once") == 2 and len(sj.get("slots") or []) == 2 and (out / "slots" / "s2" / "tree" / "main.js").exists(),
          "slots.json and slot 2's own tree copy")
    home_audit(out, "parallel")
    check(stats.get("key_bad", 1) == 0 and stats.get("key_ok", 0) > 0, f"fake API: only the fake key ({stats.get('key_ok')} requests)")
    owner = (BENCH / ".paper_lock" / "owner")
    check(not owner.exists() or "campaign-mock-validate" not in owner.read_text(), "the Paper lock was released")


def capacity_checks(out: Path, camp: dict, stats: dict, rc: int) -> None:
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    so = (out / "overnight_stdout.txt").read_text(errors="replace")
    check(rc == 0, f"capacity ramp exit 0 (rc {rc})")
    i_cost, i_start = so.find("COST ESTIMATE"), so.find("### START")
    check(0 <= i_cost < i_start and "W_max(W_max+1)/2" in so[:i_start],
          "the cost estimate (with its formula) was printed before the first world started")
    steps = [r for r in led if r.get("event") == "capacity_step"]
    check([s.get("w") for s in steps] == [1, 2], f"steps W=1 and W=2 were measured {[s.get('w') for s in steps]}")
    st = [r for r in led if r.get("event") == "start" and r.get("kind") == "capacity"]
    w2 = [r for r in st if r.get("w") == 2]
    check(len(st) == 3 and len(w2) == 2 and sorted(r.get("runner_slot") for r in w2) == [1, 2]
          and len({r.get("mc_port") for r in w2}) == 2 and _overlap(led, w2[0]["cell"], w2[1]["cell"], w2[0]["batch"]),
          f"W=2 ran two worlds at once in runner slots 1 and 2 {[(r.get('cell'), r.get('runner_slot'), r.get('mc_port')) for r in st]}")
    for s in steps:
        ws = s.get("worlds") or []
        check(len(ws) == s["w"] and all(x.get("status") == "done" and isinstance(x.get("tps"), (int, float))
                                        and 15 < x["tps"] < 21 and (x.get("decisions") or 0) > 0 and (x.get("dpah") or 0) > 0
                                        and (x.get("calls") or 0) > 0 and x.get("p50_latency_s") is not None for x in ws)
              and (s.get("machine") or {}).get("samples", 0) > 0 and (s.get("machine") or {}).get("cpu_mean") is not None
              and (s.get("machine") or {}).get("swap_start_gb") is not None and (out / s.get("machine_csv", "x")).exists(),
              f"W={s['w']}: per world TPS {[round(x.get('tps') or 0, 2) for x in ws]}, decisions/agent-hour "
              f"{[round(x.get('dpah') or 0) for x in ws]}, calls {[x.get('calls') for x in ws]}; machine "
              f"cpu {round((s.get('machine') or {}).get('cpu_mean') or 0)}% swap {(s.get('machine') or {}).get('swap_start_gb')} GB "
              f"pressure {(s.get('machine') or {}).get('pressure_counts')}; ${s.get('usd', 0):.4f}; stop rules {s.get('stop_reasons')}")
    ce = [r for r in led if r.get("event") == "capacity_end"]
    check(len(ce) == 1 and ce[0].get("reason") in ("ramp_max", "limit") and ce[0].get("recommended_w") in (1, 2)
          and ce[0].get("rules", {}).get("pressure_levels") == [4],
          f"capacity_end {[(r.get('reason'), r.get('recommended_w')) for r in ce]} with the rules used")
    md = (out / "capacity_summary.md").read_text() if (out / "capacity_summary.md").exists() else ""
    check("| 1 | 1/1 |" in md and "| 2 | 2/2 |" in md and "MOCK" in md, "capacity_summary.md has a row per step")
    check(not list(out.glob("worlds/*/EXCLUDED")) and all(
        (_world_meta(out, r.get("run_dir")).get("halt") or {}).get("enforced") is False
        for r in led if r.get("event") == "end" and r.get("kind") == "capacity"),
        "nothing excluded; the detectors only recorded (no --halt-on-error)")
    rules, _ = C.capacity_rules()
    base = steps[0] if steps else None
    for s in steps:
        print(f"  info W={s['w']}: with the default rules the verdict would be: "
              f"{C.capacity_verdict(s, base if s is not base else None, rules) or 'pass'}")
    home_audit(out, "capacity")
    check(stats.get("key_bad", 1) == 0 and stats.get("key_ok", 0) > 0, f"fake API: only the fake key ({stats.get('key_ok')} requests)")


def dayclock_checks(out: Path, camp: dict, stats: dict, rc: int) -> None:
    """world_setup.day_length_factor 2 (2026-11-29): the recorder's slower day clock in a real Paper world."""
    led = C.ledger_read(out / "campaign_ledger.jsonl")
    starts = [r for r in led if r.get("event") == "start"]
    ends = [r for r in led if r.get("event") == "end"]
    check(rc == 0 and len(starts) == 1 and [r.get("status") for r in ends] == ["done"]
          and ends[0].get("stop_reason") == "game_days_reached",
          f"exit 0; one world, done on game_days_reached (rc {rc}, {[(r.get('status'), r.get('stop_reason')) for r in ends]})")
    check(bool(starts) and starts[0].get("day_length_factor") == 2.0 and bool(ends) and ends[0].get("day_length_factor") == 2.0,
          f"ledger start/end carry day_length_factor 2 ({[r.get('day_length_factor') for r in starts + ends]})")
    d = out / str((ends or starts or [{}])[0].get("run_dir"))
    try:
        meta = json.loads((d / "run_meta.json").read_text())
    except (OSError, ValueError):
        meta = {}
    st = meta.get("stop") or {}
    ws = meta.get("world_setup") or {}
    ap = ws.get("applied") or {}
    days = 0.03
    check(st.get("day_length_factor") == 2.0 and st.get("min_per_game_day") == 40.0
          and abs(float(st.get("max_wall_s") or 0) - 4 * days * 40 * 60) <= 1
          and (meta.get("plan") or {}).get("day_length_factor") == 2.0,
          f"run_meta.stop: factor 2, 40 min per day, max wall 4 x {days} x 40 min = {4 * days * 2400:g} s "
          f"({st.get('day_length_factor')}, {st.get('min_per_game_day')}, {st.get('max_wall_s')})")
    check((ws.get("requested") or {}).get("day_length_factor") == 2 and ap.get("day_length_factor") == 2
          and ap.get("day_clock") == "plugin" and (ap.get("gamerules") or {}).get("advance_time") is False,
          f"setup requested and applied: day_length_factor 2, day_clock plugin, advance_time read back false "
          f"({ap.get('day_length_factor')}, {ap.get('day_clock')}, {(ap.get('gamerules') or {}).get('advance_time')})")
    cw = ((meta.get("conditions") or {}).get("world") or {})
    check(cw.get("day_length_factor") == 2.0, f"conditions.world.day_length_factor 2 ({cw.get('day_length_factor')})")
    dd = (st.get("day_time_at_stop") or 0) - (st.get("day_time_at_start") or 0)
    dg = (st.get("game_time_at_stop") or 0) - (st.get("game_time_at_start") or 0)
    ratio = dg / dd if dd else None
    wall = float(st.get("wall_s") or 0)
    check(dd >= days * 24000 and ratio is not None and 1.85 <= ratio <= 2.15,
          f"the stop counted day time: {dd} day ticks for {dg} game ticks (ratio {ratio and round(ratio, 3)}, want ~2); "
          f"days_elapsed {st.get('days_elapsed')}")
    check(0.85 * days * 40 * 60 <= wall < 4 * days * 40 * 60,
          f"wall time {wall:g} s: about {days} x 40 min = {days * 2400:g} s (vanilla would be {days * 1200:g} s), "
          "below the max wall")
    tps = dg / wall if wall else 0
    check(tps > 17, f"server ticks per second unchanged ({tps:.1f}; only the day clock is slower)")
    v = (meta.get("halt") or {}).get("verdicts") or {}
    tripped = sorted(k for k, x in v.items() if (x or {}).get("verdict") == "tripped")
    check(bool(v) and not tripped and v.get("paper_freeze", {}).get("verdict") == "ok"
          and v.get("low_tps", {}).get("verdict") == "ok",
          f"no detector tripped on the slow clock (paper_freeze {v.get('paper_freeze', {}).get('verdict')}, "
          f"low_tps {v.get('low_tps', {}).get('verdict')}; tripped {tripped})")
    wsr = events(d / "recorder" / "events.jsonl", {"world_state"})
    okws = bool(wsr) and all(r.get("day") == r.get("full_time", 0) // 24000
                             and r.get("time_of_day") == r.get("full_time", 0) % 24000 for r in wsr)
    rr = None
    if len(wsr) >= 2:
        a, b = wsr[0], wsr[-1]
        rr = (b["game_time"] - a["game_time"]) / max(1, b["full_time"] - a["full_time"])
        okws = okws and 1.8 <= rr <= 2.2
    check(okws, f"recorder world_state: day = full_time // 24000, time_of_day = full_time % 24000, game/full ticks "
                f"{rr and round(rr, 3)} over {len(wsr)} record(s)")
    so = (out / "overnight_stdout.txt").read_text(errors="replace") if (out / "overnight_stdout.txt").exists() else ""
    check("day_length_factor 2" in so and "40 min" in so, "the kit's plan text names the factor and 40 min per day")


def main() -> int:
    scenario, out, cfile, sfile, rc = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), int(sys.argv[5])
    camp = json.loads(cfile.read_text())
    try:
        stats = json.loads(sfile.read_text())
    except (OSError, ValueError):
        stats = {}
    key = os.environ.get("CHECK_FAKE_KEY", "")
    sys.path.insert(0, str(BENCH / "common"))
    import relpaths as _RP
    print(f"== checks: {scenario} ({_RP.scrub_text(str(out))})")
    if scenario == "main":
        main_checks(out, camp, stats, rc)
    elif scenario == "budget":
        budget_checks(out, camp, rc)
    elif scenario == "key_leak":
        key_leak_checks(out, camp, rc, key)
    elif scenario == "cycle":
        cycle_checks(out, camp, stats, rc)
    elif scenario == "parallel":
        parallel_checks(out, camp, stats, rc)
    elif scenario == "capacity":
        capacity_checks(out, camp, stats, rc)
    elif scenario == "code":
        code_checks(out, camp, stats, rc)
    elif scenario == "dayclock":
        dayclock_checks(out, camp, stats, rc)
    elif scenario == "wait":   # (2026-11-29, !waitForMessage; the checks are in check_wait_mock.py)
        import check_wait_mock
        check_wait_mock.wait_checks(out, camp, stats, rc, check, C.ledger_read)
    else:
        sys.exit(f"unknown scenario {scenario}")
    if scenario != "code":   # (the code scenario checks its relay itself, with the two probes)
        relay_checks(out, stats, scenario)
    print(f"== {scenario}: {'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}" + (f" ({len(SKIPS)} skipped)" if SKIPS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
