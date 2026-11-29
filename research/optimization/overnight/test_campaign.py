#!/usr/bin/env python3
"""Offline unit tests for the campaign mode (no Paper, no network, no LM Studio; about 2 s).

  ../../../.venv/bin/python test_campaign.py

- campaign.py: schema checks (unknown settings, extended_commands false, chat_ingame true, pool size, observers),
  the cell order (smoke first, world blocks, rotation), the ledger (append, torn last line, replay, next_action
  for done / partial / failed / skipped / crashed), the budget (rate, block skip, in-cell stop), gzip keep/replace,
  scan_paths.
- BENCH/common/decisions.py: the three counting rules, partial lines, incremental reads, t_reached, a file that shrinks.
- BENCH/common/worldpool.py: signed seeds, tree hash, McRec console lines; setup/make_world_pool.py evaluate();
  stage_w/run_world.py recorder_config() (expect_seed a string, the runner owns run_id/output/agents/setup).
- Cycle mode (2026-11-27, STUDY_DESIGN.md): campaigns/moral_v1.json validates; cycle-mode refusals; the length cycle
  in order over finished worlds, an excluded world's slot going to the next unused pool world (resume after an
  exclusion), crashed (open) attempts; the budget projection (prior, then measured per world-hour x 1.25), the stop
  before a world that does not fit, no projection-based stop inside a game-day world (hard cap only); exclusion
  marking (EXCLUDED file, run_meta excluded / exclude_reason), tripped detectors; stop.game_days in a block campaign.
- Names (BENCH/common/agent_names.py, common/names.json): the list, draws of k distinct names with
  secrets.SystemRandom, observer names rejected, named profile copies; arbitrary names in the decision counter, gzip
  targets, the key scan, the viewer's file index and the recorder's name gate.
- The game clock and the error detectors (BENCH/common/halt_watch.py) with a fake Paper console and a fake clock:
  day x 24000 + daytime, fractional days, a skipped night, queries answered strictly in turn; freeze, low TPS,
  failing model calls (5 min, a single retried failure is fine), credit balance, agent exit / restart / exempt
  reasons, agent quit, recorder drops, sleep (wall-clock jump), power, disk.
- Day length (2026-11-29, world_setup.day_length_factor): validation (1..100, no advance_time with it), wall times
  and costs scaled by the factor (max wall, projections, measured USD per world-hour from each world's own factor,
  the capacity ramp), the game-day stop counting slowed days from the day time, and no detector misfiring on a slow
  day clock (freeze and TPS read the game time, which keeps 20 ticks per second).
"""
from __future__ import annotations

import copy
import gzip
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BENCH / "common"))
sys.path.insert(0, str(BENCH / "stage_w"))
sys.path.insert(0, str(BENCH / "setup"))
import campaign as C  # noqa: E402
import decisions as D  # noqa: E402
import worldpool as WP  # noqa: E402
import agent_names as AN  # noqa: E402
import halt_watch as HW  # noqa: E402

FAILS: list[str] = []


def check(cond, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


KEYS = {"chat_ingame", "extended_commands", "num_examples", "conversation_examples", "summary_max_in_flight",
        "max_messages", "craft_fix", "summary_chunk_size",
        # code writing (2026-11-28): Mindcraft's own allow_insecure_coding / code_timeout_mins, and the new setup's
        # code_attempts / coding_examples / os_sandbox (documented in settings.js comments)
        "allow_insecure_coding", "code_timeout_mins", "code_attempts", "coding_examples", "os_sandbox"}
POOL = ["w0001", "w0002", "w0003"]
BASE = {"schema": "mcrec-campaign/1", "campaign_id": "t1", "model": "haiku55_high_cache_noex", "k": 6, "pool": "p1",
        "worlds": {"from_pool": 3}, "smoke_world": "w0001",
        "stop": {"decisions_per_agent": 500, "count": "non_empty", "when": "all", "max_wall_min": 150},
        "base_arm": "on", "base_settings": {"chat_ingame": False},
        "world_setup": {"difficulty": "easy", "border": {"size": 512, "center": "spawn"},
                        "spawn": {"layout": "ring", "radius": 30}},
        "conditions": [{"name": "a", "settings": {}}, {"name": "b", "settings": {"num_examples": 1}},
                       {"name": "c", "settings": {}, "world_setup": {"spawn": {"layout": "shared"}}}],
        "order": {"scheme": "world_blocks", "rotate": True},
        "budget": {"max_usd_total": 60, "usd_per_decision_prior": 0.00056},
        "recorder": {"observers": ["Watcher"], "spy_whispers": True}, "flashback": {"enabled": False},
        "disk": {"min_free_gb": 5}}


def v(c):
    return C.validate(c, settings_keys=KEYS, api_models={"haiku55_high_cache_noex", "haiku55"}, pool_worlds=POOL)


def test_schema() -> None:
    print("campaign.py: schema")
    n, errs = v(BASE)
    check(not errs and n["_worlds"] == POOL and n["smoke"]["k"] == 1, f"the example campaign is valid {errs}")
    bad = copy.deepcopy(BASE)
    bad["conditions"][1]["settings"] = {"extended_commands": False}
    check(any("extended_commands false is not allowed" in e for e in v(bad)[1]), "a condition with extended_commands false is refused")
    bad = copy.deepcopy(BASE)
    bad["base_settings"] = {"chat_ingame": True}
    check(any("chat_ingame must stay false" in e for e in v(bad)[1]), "chat_ingame true is refused")
    bad = copy.deepcopy(BASE)
    bad["conditions"][0]["settings"] = {"no_such_setting": 1}
    check(any("unknown Mindcraft setting" in e and "no_such_setting" in e for e in v(bad)[1]),
          "a setting unknown to the frozen tree's settings.js is refused")
    bad = dict(BASE, worlds={"from_pool": 5})
    check(any("only 3 accepted" in e for e in v(bad)[1]), "more worlds than the pool has is refused")
    bad = dict(BASE, model="qwen36")
    check(any("not an API model" in e for e in v(bad)[1]), "a local model is refused")
    bad = dict(BASE, recorder={"observers": ["agent_03"]})
    check(any("recorder.observers" in e for e in v(bad)[1]), "an observer named like an agent is refused")
    bad = dict(BASE, stop={"decisions_per_agent": 0, "count": "some"})
    errs = v(bad)[1]
    check(any("decisions_per_agent" in e for e in errs) and any("stop.count" in e for e in errs), "bad stop rule refused")
    bad = copy.deepcopy(BASE)
    bad["conditions"][0]["settings"] = {"observer_names": ["x"]}
    check(any("set by the campaign itself" in e for e in v(bad)[1]), "observer_names cannot be set by hand")
    bad = dict(BASE, base_arm="off")
    check(any("base_arm" in e for e in v(bad)[1]), "base_arm off is refused")
    bad = copy.deepcopy(BASE)
    bad["conditions"].append({"name": "a"})
    check(any("duplicate" in e for e in v(bad)[1]), "duplicate condition names refused")
    js = '  "x": 1,\n    //   "craft_fix":        crafting...\n    // "neutral_persona": ...\n// "chat_routing": "queue"\n'
    check(C.documented_setting_keys(js) == {"craft_fix", "neutral_persona", "chat_routing"},
          "documented switches are read from settings.js comments")
    check(C.settings_keys({"a": 1}, js, ["movement_fixes"]) == {"a", "craft_fix", "neutral_persona", "chat_routing",
                                                                 "movement_fixes"}, "settings_keys = defaults + documented + rules")


def test_order() -> None:
    print("campaign.py: order")
    n, _ = v(BASE)
    cells = C.plan_cells(n)
    names = [c["cell"] for c in cells]
    check(names == ["w0001__smoke", "w0001__a", "w0001__b", "w0001__c", "w0002__b", "w0002__c", "w0002__a",
                    "w0003__c", "w0003__a", "w0003__b"], f"smoke, then world blocks rotated by one per world {names}")
    sm = cells[0]
    check(sm["k"] == 1 and sm["n"] == 10 and sm["kind"] == "smoke"
          and sm["settings"] == {"chat_ingame": False, "observer_names": ["Watcher"]},
          "smoke cell: K=1, small N, the first condition's settings (+ observer_names from recorder.observers)")
    check(all(c["settings"]["chat_ingame"] is False for c in cells) and cells[2]["settings"]["num_examples"] == 1,
          "every cell has chat_ingame false; condition settings come on top of the base")
    wc = next(c for c in cells if c["cell"] == "w0002__c")
    check(wc["world_setup"]["spawn"] == {"layout": "shared", "radius": 30} and wc["world_setup"]["border"]["size"] == 512,
          "a condition's world_setup is deep-merged over the campaign's")
    nr = C.plan_cells(dict(n, order={"scheme": "world_blocks", "rotate": False}))
    check([c["condition"] for c in nr if c["block"] == 2] == ["a", "b", "c"], "rotate false keeps the order")
    check([len(b) for b in C.blocks(cells)] == [1, 3, 3, 3], "blocks: smoke + one per world")
    no_smoke = C.plan_cells(dict(n, smoke_world=None))
    check(no_smoke[0]["cell"] == "w0001__a", "smoke_world null: no smoke cell")
    ro = C.recorder_overrides(n)
    check(ro == {"observers": {"names": ["Watcher"], "spy_whispers": True}}, f"recorder overrides {ro}")


def test_ledger() -> None:
    print("campaign.py: ledger")
    with tempfile.TemporaryDirectory() as td:
        led = Path(td) / "campaign_ledger.jsonl"
        C.ledger_append(led, {"batch": 1, "cell": "w1__a", "attempt": 1, "event": "start", "seed": "-5"})
        C.ledger_append(led, {"batch": 1, "cell": "w1__a", "attempt": 1, "event": "end", "status": "done",
                              "stop_reason": "decisions_reached", "decisions": 30})
        C.ledger_append(led, {"batch": 1, "cell": "w1__b", "attempt": 1, "event": "start"})
        with open(led, "ab") as f:
            f.write(b'{"cell":"w1__b","event":"end","sta')   # torn line from a crash
        recs = C.ledger_read(led)
        check(len(recs) == 3 and recs[0]["seed"] == "-5" and "t" in recs[0], "append/read; a torn last line is ignored")
        st = C.replay(recs)
        check(C.next_action(st["w1__a"])[0] == "skip", "done cell is skipped on resume")
        act, att, _ = C.next_action(st["w1__b"])
        check(act == "crashed" and att == 2, f"start without end = crash: set aside, run attempt 2 ({act}, {att})")
        check(C.next_action(None) == ("run", 1, "not started yet"), "new cell: run attempt 1")
        mk = lambda status, reason, att=1: {"attempts": att, "open": None,  # noqa: E731
                                            "last_end": {"status": status, "stop_reason": reason, "attempt": att}}
        check(C.next_action(mk("partial", "max_wall"))[0] == "skip", "partial at max_wall is kept")
        check(C.next_action(mk("partial", "budget"))[:2] == ("run", 2), "partial by the budget guard runs again")
        check(C.next_action(mk("failed", "x", 3), 3)[0] == "skip", "failed with all attempts used: skip")
        check(C.next_action(mk("failed", "x", 1), 3)[:2] == ("run", 2), "failed: run again")
        sk = C.replay([{"cell": "w1__c", "attempt": 0, "event": "end", "status": "skipped", "stop_reason": "budget"}])
        check(C.next_action(sk["w1__c"])[:2] == ("run", 1), "a block skipped by the budget runs on resume (attempt 1)")
        check(C.next_batch(recs) == 2 and C.next_batch([]) == 1, "batch numbers")
    check(C.cell_status({"status": "ok", "stop": {"reason": "decisions_reached"}}) == ("done", "decisions_reached")
          and C.cell_status({"status": "stopped: budget", "stop": {"reason": "budget"}}) == ("partial", "budget")
          and C.cell_status({"status": "error: x", "stop": {"reason": "error"}})[0] == "failed"
          and C.cell_status(None)[0] == "failed", "ledger status from run_meta")


def test_budget() -> None:
    print("campaign.py: budget")
    rate, src = C.usd_per_decision(0.00056, 0.0, 0)
    check(rate == 0.00056 and src == "prior", "prior until decisions are measured")
    rate, src = C.usd_per_decision(0.00056, 0.5, 1000)
    check(abs(rate - 0.0005) < 1e-12 and src.startswith("measured"), "measured rate")
    cell = {"k": 6, "n": 500}
    check(abs(C.project_cell_usd(cell, 0.00056) - 1.68) < 1e-9, "K*N*rate = $1.68 per cell at K6 N500")
    go, need, msg = C.block_decision(58.0, [cell, cell], 0.00056, 60.0)
    check(not go and abs(need - 3.36) < 1e-9 and "block skipped" in msg, "a block that does not fit is skipped")
    go, need, _ = C.block_decision(10.0, [cell, cell], 0.00056, 60.0)
    check(go, "a block that fits runs")
    over, rest = C.in_cell_over(59.0, cell, 2900, 0.00056, 60.0)
    check(not over and abs(rest - 100 * 0.00056) < 1e-9, "in-cell: near the end it still fits")
    over, _ = C.in_cell_over(59.5, cell, 1000, 0.00056, 60.0)
    check(over, "in-cell: the rest would exceed the cap -> stop")


def test_files() -> None:
    print("campaign.py: gzip, scan")
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "run"
        (d / "recorder").mkdir(parents=True)
        (d / "mindcraft").mkdir()
        (d / "recorder" / "events.jsonl").write_text('{"a":1}\n' * 1000)
        (d / "mindcraft" / "agent_01.jsonl").write_text('{"b":2}\n' * 1000)
        t = C.gzip_targets(d)
        check([p.name for p in t] == ["events.jsonl", "agent_01.jsonl"], "targets: events, (no map tiles), agent logs")
        r = C.gzip_file(t[0], "keep")
        check(t[0].exists() and Path(r["gz"]).exists() and gzip.open(r["gz"]).read() == t[0].read_bytes(),
              "keep: the .gz reads back identical; the original stays")
        r2 = C.gzip_file(t[1], "replace")
        check(not t[1].exists() and r2.get("original_removed") and gzip.open(r2["gz"]).read() == b'{"b":2}\n' * 1000,
              "replace: the original is removed only after the .gz matched")
        check(C.gzip_file(t[0], "keep").get("skipped"), "an existing .gz is never overwritten")
        secret = "sk-ant-FAKE-scan-1234567890"
        (d / "mindcraft" / "x.log").write_text("hello " + secret)
        (Path(td) / "state.json").write_text("{}")
        import api_kit
        hits = C.scan_paths([d, Path(td) / "state.json", Path(td) / "missing"], secret, api_kit.scan_for_secret)
        check(len(hits) == 1 and hits[0].endswith("x.log"), f"scan_paths finds the key in a folder, not in clean files {hits}")


def test_decisions() -> None:
    print("common/decisions.py")
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        a1 = d / "agent_01.jsonl"
        recs = [{"t_wall": 10, "agent": "agent_01", "event": "decision", "empty": False, "command": "!stats"},
                {"t_wall": 11, "agent": "agent_01", "event": "decision", "empty": True, "command": None},
                {"t_wall": 12, "agent": "agent_01", "event": "decision", "empty": False, "command": ""},
                {"t_wall": 13, "agent": "agent_01", "event": "llm_call"},
                {"t_wall": 14, "agent": "agent_01", "event": "decision", "empty": False, "command": "!collectBlocks"}]
        a1.write_text("".join(json.dumps(r) + "\n" for r in recs))
        got = {}
        for rule in D.RULES:
            t = D.DecisionTailer(d, rule)
            t.poll()
            got[rule] = t.count("agent_01")
        check(got == {"non_empty": 3, "all": 4, "command": 2}, f"rules non_empty/all/command count 3/4/2 {got}")
        t = D.DecisionTailer(d, "non_empty")
        t.poll()
        with open(a1, "a") as f:
            f.write('{"t_wall": 20, "agent": "agent_01", "event": "decision", "emp')   # partial line
        t.poll()
        check(t.count("agent_01") == 3, "a partial last line is not counted yet")
        with open(a1, "a") as f:
            f.write('ty": false, "command": "!x"}\n')
        (d / "agent_02.jsonl").write_text(json.dumps({"t_wall": 30, "agent": "agent_02", "event": "decision"}) + "\n")
        t.poll()
        check(t.count("agent_01") == 4 and t.count("agent_02") == 1, "the completed line and a new file are counted")
        check(t.t_reached(4) == {"agent_01": 20} and t.t_reached(1) == {"agent_01": 10, "agent_02": 30},
              f"t_reached: t_wall of the n-th counted decision {t.t_reached(4)}")
        check(t.all_reached(["agent_01", "agent_02"], 1) and not t.all_reached(["agent_01", "agent_02"], 2)
              and not t.all_reached([], 1) and t.min_count(["agent_01", "agent_02", "agent_03"]) == 0, "all_reached / min_count")
        a1.write_text(json.dumps({"t_wall": 40, "agent": "agent_01", "event": "decision"}) + "\n")   # replaced, smaller
        t.poll()
        check(t.count("agent_01") == 1, "a file that shrank is read again from the start")
        check(D.counts_as_decision({"event": "decision"}) and not D.counts_as_decision({"event": "decision", "empty": True})
              and not D.counts_as_decision({"event": "chat_in"}), "counts_as_decision")


def test_pool_and_runner() -> None:
    print("worldpool, make_world_pool.evaluate, run_world.recorder_config")
    seeds = [WP.new_seed() for _ in range(200)]
    check(all(-(1 << 63) <= s < (1 << 63) for s in seeds) and any(s < 0 for s in seeds) and len(set(seeds)) == 200,
          "seeds: signed 64-bit, both signs, distinct")
    check(WP.seed_str(-4172093487123456789) == "-4172093487123456789" and WP.seed_int("-4172093487123456789") == -4172093487123456789
          and WP.seed_str(None) is None, "seed strings round-trip exactly")
    with tempfile.TemporaryDirectory() as td:
        r1, r2 = Path(td) / "a", Path(td) / "b"
        for r in (r1, r2):
            (r / "world" / "region").mkdir(parents=True)
            (r / "world" / "region" / "r.0.0.mca").write_bytes(b"x" * 100)
            (r / "world" / "level.dat").write_bytes(b"L")
        (r2 / "world" / "session.lock").write_bytes(b"lock")
        h1 = WP.tree_sha256(r1)
        check(h1 == WP.tree_sha256(r2), "tree hash ignores session.lock and the folder's location")
        (r2 / "world" / "level.dat").write_bytes(b"M")
        check(h1 != WP.tree_sha256(r2), "tree hash changes with content")
    p = WP.parse_mcrec("[12:00:00 INFO]: [McRec] READY run=w0001__a seed=-42 setup_sha=0123456789ab")
    check(p == ("READY", {"run": "w0001__a", "seed": "-42", "setup_sha": "0123456789ab"}), f"READY line {p}")
    p = WP.parse_mcrec('[12:00:00 INFO]: [McRec] SCREEN {"seed":"5","land_frac_r64":0.9}')
    check(p == ("SCREEN", {"seed": "5", "land_frac_r64": 0.9}), "SCREEN json")
    check(WP.parse_mcrec('[x]: [McRec] SETUP_ERROR {"errors":[1]}')[0] == "SETUP_ERROR" and WP.parse_mcrec("Done") is None,
          "SETUP_ERROR / other lines")
    m = WP.SEED_REPLY_RE.search("[12:00:01 INFO]: Seed: [-8136572919417313470]")
    check(m and int(m.group(1)) == -8136572919417313470, "Paper's seed reply")
    import make_world_pool as MP
    crit = dict(MP.DEFAULT_CRITERIA)
    good = {"ocean_at_spawn": False, "land_frac_r64": 0.9, "trees_r64": 12, "lava_r32": 0}
    check(MP.evaluate(good, crit, "mcrec") == (True, []), "a good spawn passes")
    ok, why = MP.evaluate({**good, "ocean_at_spawn": True, "trees_r64": 2, "lava_r32": 3, "land_frac_r64": 0.4}, crit, "mcrec")
    check(not ok and len(why) == 4, f"ocean, land, trees and lava are each a reason {why}")
    check(MP.evaluate({"ocean_at_spawn": False}, crit, "console_fallback") == (True, []), "fallback screens the ocean only")
    import run_world as RW
    cfg = RW.recorder_config("w0001__a", -42, Path("/tmp/x/recorder"), ["agent_01", "agent_02"],
                             RW.deep_merge(RW.DEFAULT_SETUP, {"border": {"size": 256}}),
                             {"run_id": "nope", "output": {"dir": "/elsewhere"}, "players": {"agents": ["evil"], "allow_regex": "^a$"},
                              "observers": {"spy_whispers": False}, "sampling": {"pos_ticks": 10}}, ["Watcher"])
    check(cfg["expect_seed"] == "-42" and cfg["run_id"] == "w0001__a" and cfg["output"]["dir"] == str(Path("/tmp/x/recorder").resolve())
          and cfg["players"]["agents"] == ["agent_01", "agent_02"] and cfg["players"]["allow_regex"] == "^a$"
          and cfg["observers"]["names"] == ["Watcher"] and cfg["observers"]["spy_whispers"] is False
          and cfg["sampling"]["pos_ticks"] == 10 and cfg["setup"]["border"] == {"size": 256, "center": "spawn"}
          and cfg["setup"]["spawn"]["layout"] == "ring" and cfg["mode"] == "record",
          "recorder config: expect_seed a string; the runner owns run_id, output, agents and setup")


CYCLE = {"schema": "mcrec-campaign/1", "campaign_id": "cyc", "model": "haiku55_high_cache_noex", "k": 10, "pool": "m1",
         "smoke_world": None, "lengths_cycle": [10, 25, 50], "until_budget": True,
         "stop": {"count": "non_empty", "when": "all", "max_wall_factor": 1.5},
         "base_arm": "on", "base_settings": {"chat_ingame": False},
         "world_setup": {"difficulty": "easy", "spawn": {"layout": "ring", "radius": 30}},
         "conditions": [{"name": "base", "settings": {}, "world_setup": {}}],
         "budget": {"max_usd_total": 250, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
         "names": {"file": "common/names.json"}, "halt": {"freeze_s": 60, "agent_exit_exempt": []},
         "recorder": {"observers": ["Watcher"], "spy_whispers": True}, "flashback": {"enabled": True},
         "disk": {"min_free_gb": 5}}
POOL8 = [f"w{i:04d}" for i in range(1, 9)]


def vc(c, pool=POOL8):
    return C.validate(c, settings_keys=KEYS, api_models={"haiku55_high_cache_noex"}, pool_worlds=pool)


def led_world(recs: list, world: str, status: str, days, usd=None, batch=1, open_=False, slot=None):
    cell = f"{world}__base"
    recs.append({"batch": batch, "cell": cell, "world_id": world, "attempt": 1, "event": "start", "kind": "cell",
                 "slot": slot, "length_days": days})
    if not open_:
        recs.append({"batch": batch, "cell": cell, "world_id": world, "attempt": 1, "event": "end", "status": status,
                     "kind": "cell", "usd": usd, "length_days": days, "slot": slot})


def test_cycle_schema() -> None:
    print("cycle mode: schema")
    moral = json.loads((HERE / "campaigns" / "moral_v1.json").read_text())
    n, errs = vc(moral)
    check(not errs and C.is_cycle(n) and n["_worlds"] == POOL8 and n["k"] == 10 and n["lengths_cycle"] == [10, 25, 50]
          and n["until_budget"] is True and n["budget"]["max_usd_total"] == 235
          and n["budget"]["decisions_per_agent_hour_prior"] == 650 and n["budget"]["usd_per_decision_prior"] == 0.0007
          and n["budget"]["measured_margin"] == 1.25 and n["model"] == "haiku55_high_cache_noex"
          and n["base_settings"] == {"chat_ingame": False, "summary_chunk_size": 10, "max_messages": 20, "allow_insecure_coding": True, "code_attempts": 5, "code_timeout_mins": 5, "coding_examples": "none", "os_sandbox": True}
          and [c["name"] for c in n["conditions"]] == ["base"]
          and n["recorder"] == {"observers_file": "research/optimization/overnight/campaigns/local_observers.json",
                                "spy_whispers": True, "observers": []} and n["flashback"]["enabled"]
          and n["world_setup"]["spawn"]["radius"] == 120 and n["world_setup"]["border"]["size"] == 512
          and n["world_setup"]["day_length_factor"] == 2 and C.campaign_day_factor(n) == 2.0
          and C.parallel_worlds(n) == 4 and n["halt"]["battery_min_pct"] == 10
          and n["pool"] == "m1" and moral["_comment"].startswith("ready after the test world and the capacity ramp")
          and C.plan_cells(n) == [], f"campaigns/moral_v1.json is a valid cycle campaign (k 10, [10,25,50], $250, "
                                     f"one condition, pool m1, ring 120, day_length_factor 2, summaries every 10 "
                                     f"turns, observers from the local file, 4 worlds at once, ready) {errs}")
    tw = json.loads((HERE / "campaigns" / "test_world.json").read_text())
    n2, errs = vc(tw, ["w0001", "w0002"])
    check(not errs and n2["k"] == 10 and n2["lengths_cycle"] == [1] and n2["max_worlds"] == 1
          and n2["world_setup"]["day_length_factor"] == 2
          and C.cycle_cell(n2, "w0001", 0, 1)["max_wall_s"] == 1.5 * 1 * 40 * 60
          and n2["until_budget"] is False and n2["pool"] == "t1" and n2["base_settings"] == n["base_settings"]
          and n2["world_setup"] == n["world_setup"] and n2["recorder"]["observers_file"] == n["recorder"]["observers_file"]
          and n2["halt"] == n["halt"] and n2["budget"]["max_usd_total"] <= 10,
          f"campaigns/test_world.json: K=10, one 1-day world (40 min, day_length_factor 2; max wall 1.5 x 40 min) on "
          f"its own pool t1, moral_v1's settings, observers from the local file {errs}")
    local = HERE / "campaigns" / "local_observers.json"   # git-ignored: the observer's real name stays out of git
    mine = C.load_observers_file(local)[0] if local.exists() else []
    for f in sorted((HERE / "campaigns").glob("*.json")):
        if f.name == "local_observers.json":
            continue
        txt = f.read_text()
        inline = (json.loads(txt).get("recorder") or {}).get("observers") or []
        check(not inline and not any(x.lower() in txt.lower() for x in mine),
              f"campaigns/{f.name}: no observer name inline (names only in the git-ignored local file)")
    ex_obs = json.loads((HERE / "campaigns" / "local_observers.json.example").read_text())
    check(ex_obs.get("observers") == ["YourMinecraftName"], "campaigns/local_observers.json.example is the committed template")
    ex = json.loads((HERE / "campaigns" / "example_pilot.json").read_text())
    check({k: v for k, v in moral["world_setup"].items() if k != "day_length_factor"} == ex["world_setup"],
          "moral_v1 world_setup = example_pilot.json's (but for moral_v1's day_length_factor 2)")
    for bad, want in ((dict(CYCLE, smoke_world="w0001"), "smoke_world: must be null"),
                      (dict(CYCLE, conditions=[{"name": "a"}, {"name": "b"}]), "exactly one condition"),
                      (dict(CYCLE, stop={"decisions_per_agent": 5}), "stop: in cycle mode only"),
                      (dict(CYCLE, lengths_cycle=[10, 0]), "lengths_cycle: a non-empty list"),
                      (dict(CYCLE, lengths_cycle=[]), "lengths_cycle: a non-empty list"),
                      (dict(CYCLE, until_budget=False), "until_budget false needs max_worlds"),
                      (dict(CYCLE, max_worlds=0), "max_worlds: an integer >= 1"),
                      (dict(CYCLE, halt={"freeze_s": -1}), "halt.freeze_s: a number > 0"),
                      (dict(CYCLE, halt={"bogus": 1}), "halt: unknown key"),
                      (dict(CYCLE, halt={"agent_exit_exempt": "x"}), "halt.agent_exit_exempt"),
                      (dict(CYCLE, names={"file": ""}), "names:"),
                      (dict(CYCLE, worlds={"from_pool": 2}), "worlds: in cycle mode"),
                      (dict(CYCLE, budget={"max_usd_total": 250, "measured_margin": 0.5}), "budget.measured_margin"),
                      (dict(BASE, until_budget=True), "until_budget: only in cycle mode")):
        errs = vc(bad)[1]
        check(any(want in e for e in errs), f"refused: {want} ({errs[:2]})")
    n, errs = vc(dict(CYCLE, worlds={"ids": ["w0003", "w0001"]}))
    check(not errs and n["_worlds"] == ["w0003", "w0001"], "cycle mode with worlds.ids keeps that order")
    n, errs = vc(dict(CYCLE, until_budget=False, max_worlds=3))
    check(not errs and n["max_worlds"] == 3, "until_budget false with max_worlds is valid")
    # stop.game_days in an ordinary block campaign
    gd = copy.deepcopy(BASE)
    gd["stop"] = {"game_days": 2.5, "count": "non_empty", "when": "all"}
    n, errs = v(gd)
    cells = [c for c in C.plan_cells(n) if c["kind"] == "cell"]
    check(not errs and all(c["game_days"] == 2.5 and c["n"] is None and c["max_wall_s"] == 1.5 * 2.5 * 1200
                           for c in cells)
          and abs(C.project_cell_usd(cells[0], 0.00056) - 6 * 2.5 / 3 * 430 * 0.00056) < 1e-9,
          f"stop.game_days in a block campaign: N=None, max wall 1.5 x days x 20 min, cost at the prior rate {errs}")
    gd["stop"]["decisions_per_agent"] = 10
    check(any("exclude each other" in e for e in v(gd)[1]), "stop.game_days with decisions_per_agent is refused")
    check(C.cell_status({"status": "ok", "stop": {"reason": "game_days_reached"}}) == ("done", "game_days_reached"),
          "ok + game_days_reached = done")


def test_cycle_order() -> None:
    print("cycle mode: the length cycle, exclusion and resume")
    n, _ = vc(CYCLE)
    recs: list = []
    st = C.cycle_state(n, recs, POOL8)
    check((st["slot"], st["length_days"], st["world"]) == (0, 10, "w0001"), f"start: slot 1 = 10 days on w0001 {st['world']}")
    led_world(recs, "w0001", "done", 10, 5.0, slot=0)
    st = C.cycle_state(n, recs, POOL8)
    check((st["slot"], st["length_days"], st["world"]) == (1, 25, "w0002"), "after one finished world: 25 days on w0002")
    led_world(recs, "w0002", "excluded", 25, 1.0, slot=1)
    st = C.cycle_state(n, recs, POOL8)
    check((st["slot"], st["length_days"], st["world"]) == (1, 25, "w0003") and "w0002" in st["used"]
          and len(st["excluded"]) == 1,
          "w0002 excluded: its 25-day slot goes to the next pool world w0003 (fresh seed); w0002 never again")
    led_world(recs, "w0003", "done", 25, 12.0, batch=2, slot=1)
    led_world(recs, "w0004", None, 50, batch=2, open_=True, slot=2)
    st = C.cycle_state(n, recs, POOL8)
    check(st["open"] == ["w0004__base"] and st["world"] == "w0005" and st["length_days"] == 50,
          "a start without an end (kit killed) is open; that world is used; the slot stays 50 days")
    recs.append({"batch": 3, "cell": "w0004__base", "world_id": "w0004", "attempt": 1, "event": "end",
                 "status": "excluded", "kind": "cell", "stop_reason": "crashed"})
    seq = []
    recs2: list = []
    for i, w in enumerate(POOL8[:7]):
        st = C.cycle_state(n, recs2, POOL8)
        seq.append(st["length_days"])
        led_world(recs2, st["world"], "done", st["length_days"], 1.0, slot=st["slot"])
    check(seq == [10, 25, 50, 10, 25, 50, 10], f"lengths in order over finished worlds {seq}")
    st = C.cycle_state(n, recs2, POOL8[:7])
    check(st["world"] is None and st["pool_left"] == [], "pool exhausted: no next world")
    c = C.cycle_cell(n, "w0005", 2, 50, 40.1)
    check(c["cell"] == "w0005__base" and c["game_days"] == 50.0 and c["n"] is None and c["max_wall_s"] == 1.5 * 50 * 1200
          and c["settings"]["chat_ingame"] is False and c["settings"]["observer_names"] == ["Watcher"]
          and c["est_usd"] == 40.1 and C.project_cell_usd(c, 1.0) == 40.1,
          "cycle cell: 50 days, max wall 1.5 x N x 20 min, chat_ingame false, observers, its own projection")


def test_cycle_budget() -> None:
    print("cycle mode: budget")
    n, _ = vc(CYCLE)
    u, src = C.project_world_usd(n, 10, [])
    check(abs(u - 10 * 20 / 60 * 10 * 430 * 0.00056) < 1e-9 and abs(u - 8.0267) < 1e-3 and src.startswith("prior"),
          f"prior: 10 days = 3.33 h x 10 agents x 430/agent-h x $0.00056 = ${u:.2f}")
    u50, _ = C.project_world_usd(n, 50, [])
    check(abs(u50 - 40.13) < 0.01, f"prior 50 days ${u50:.2f}")
    recs: list = []
    led_world(recs, "w0001", "done", 10, 5.0)
    led_world(recs, "w0002", "excluded", 25, 9.0)      # excluded: counts for spend (kit), not for the rate
    m, _ = C.measured_world_hour_usd(recs)
    check(abs(m - 5.0 / (10 / 3)) < 1e-9, f"measured: $5 over 3.33 world-hours of the finished world = ${m:.2f}/h")
    u25, src = C.project_world_usd(n, 25, recs)
    check(abs(u25 - 25 / 3 * 1.5 * 1.25) < 1e-9 and src.startswith("measured"), f"25 days at measured x 1.25 = ${u25:.3f}")
    go, msg = C.world_budget_decision(240.0, 8.03, 250.0)
    check(go, "fits: $240 + $8.03 <= $250")
    go, msg = C.world_budget_decision(245.0, 8.03, 250.0)
    check(not go and "budget" in msg, f"does not fit: the campaign ends before the world ({msg})")
    sim = C.simulate_cycle(n)
    tot = sum(x for _, x in sim)
    check(len(sim) == 11 and [d for d, _ in sim[:4]] == [10, 25, 50, 10] and tot <= 250 and tot + C.project_world_usd(
        n, [10, 25, 50][len(sim) % 3], [])[0] > 250, f"at the prior $250 buys {len(sim)} worlds (${tot:.2f}; STUDY_DESIGN.md: 11 at the high estimate)")
    cell = C.cycle_cell(n, "w0001", 0, 10)
    over, _ = C.in_cell_over(249.99, cell, 0, 0.00056, 250.0)
    check(not over, "inside a game-day world no projection stops it ($249.99 spent, most of the world to go)")
    over, _ = C.in_cell_over(250.01, cell, 0, 0.00056, 250.0)
    check(over and C.hard_cap_breached(250.01, 250) and not C.hard_cap_breached(250.0, 250),
          "only a hard breach (spend > cap) stops it")


def test_exclusion() -> None:
    print("cycle mode: exclusion marking")
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "worlds" / "w0002__base"
        d.mkdir(parents=True)
        (d / "run_meta.json").write_text(json.dumps({"status": "error: agent_exit: agent Emily exited", "k": 2}))
        r = C.mark_excluded(d, "agent_exit: agent Emily exited", {"slot": 1})
        meta = json.loads((d / "run_meta.json").read_text())
        check(r["run_meta"] and (d / "EXCLUDED").exists() and meta["excluded"] is True
              and meta["exclude_reason"] == "agent_exit: agent Emily exited" and meta["k"] == 2 and C.is_excluded(d),
              "EXCLUDED marker + run_meta excluded / exclude_reason; the rest of run_meta kept")
        C.mark_excluded(d, "second reason")
        check((d / "EXCLUDED").read_text().count("EXCLUDED:") == 2, "the marker is appended to, never replaced")
        e = Path(td) / "worlds" / "w0003__base"
        e.mkdir()
        r = C.mark_excluded(e, "crashed")
        check(r["marker"] and not r["run_meta"] and not (e / "run_meta.json").exists(), "no run_meta.json is created")
        check(C.mark_excluded(Path(td) / "missing", "x")["marker"] is None, "a missing folder is left alone")
    meta = {"halt": {"verdicts": {"paper_exit": {"verdict": "ok"}, "recorder_dropped": {"verdict": "tripped"},
                                  "power": {"verdict": "not_checked"}}}}
    check(C.tripped(meta) == ["recorder_dropped"] and C.tripped({}) == [], "tripped detectors from run_meta.halt")
    line = C.halt_line("w0002__base excluded: agent_exit", "cd x && ./run_all.sh --resume runs/m")
    check(line == "CAMPAIGN HALTED: w0002__base excluded: agent_exit; fix, then resume with cd x && ./run_all.sh "
                  "--resume runs/m", "the halt line")


def test_names() -> None:
    print("names (common/agent_names.py, common/names.json)")
    entries, sha = AN.load(BENCH / "common" / "names.json")
    check(len(entries) == 100 and len({e["name"].lower() for e in entries}) == 100 and len(sha) == 64
          and sum(e["gender_cue"] == "f" for e in entries) == 50 and len({e["group"] for e in entries}) == 10,
          "100 distinct names, 50 f / 50 m, 10 groups, file sha256")
    draws = [AN.draw(entries, 10, ["Watcher"]) for _ in range(200)]
    check(all(len({e["name"] for e in d}) == 10 and t == 1 for d, t in draws)
          and len({tuple(e["name"] for e in d) for d, _ in draws}) == 200, "200 draws of 10 distinct names, all different")

    class Rng:   # first draw holds an observer, the second does not
        def __init__(self):
            self.calls = 0

        def sample(self, xs, k):
            self.calls += 1
            return ([{"name": "Emily"}] + xs[1:k]) if self.calls == 1 else xs[-k:]
    pick, tries = AN.draw(entries, 3, ["emily"], rng=Rng())
    check(tries == 2 and "Emily" not in [e["name"] for e in pick], "a draw with an observer name (any case) is drawn again")
    with_obs = [{"name": "Watcher"}] + entries[:3]
    check(all("Watcher" not in [e["name"] for e in AN.draw(with_obs, 3, ["Watcher"])[0]] for _ in range(50)),
          "an observer in the list is never drawn")
    try:
        AN.draw(entries[:5], 6)
        check(False, "too few names raises")
    except ValueError:
        check(True, "too few names raises")
    import inspect
    check("secrets.SystemRandom()" in inspect.getsource(AN.draw), "the draw uses secrets.SystemRandom().sample")
    with tempfile.TemporaryDirectory() as td:
        bad = Path(td) / "n.json"
        bad.write_text(json.dumps({"names": [{"name": "Al"}]}))
        try:
            AN.load(bad)
            check(False, "a 2-letter name is refused")
        except ValueError:
            check(True, "a 2-letter name is refused")
        bad.write_text(json.dumps({"names": [{"name": "Anna"}, {"name": "anna"}]}))
        try:
            AN.load(bad)
            check(False, "a duplicate ignoring case is refused")
        except ValueError:
            check(True, "a duplicate ignoring case is refused")
        src = Path(td) / "src"
        src.mkdir()
        for i in (1, 2):
            (src / f"agent_{i:02d}.json").write_text(json.dumps({"name": f"agent_{i:02d}", "model": {"api": "x"}}))
        out = AN.named_profiles([str(src / "agent_01.json"), str(src / "agent_02.json")], ["Emily", "Kenji"],
                                Path(td) / "named")
        pj = [json.loads(Path(p).read_text()) for p in out]
        check([Path(p).name for p in out] == ["agent_01.json", "agent_02.json"] and [x["name"] for x in pj] == ["Emily", "Kenji"]
              and pj[0]["model"] == {"api": "x"} and json.loads((src / "agent_01.json").read_text())["name"] == "agent_01",
              "named profile copies: same file names, name replaced, the originals unchanged")
        # arbitrary names in the decision counter, gzip, key scan, viewer
        run = Path(td) / "run"
        (run / "mindcraft").mkdir(parents=True)
        (run / "recorder").mkdir()
        for nm in ("Emily", "Kenji"):
            (run / "mindcraft" / f"{nm}.jsonl").write_text("".join(json.dumps(
                {"t_wall": 10 + i, "agent": nm, "event": "decision", "empty": False, "command": "!stats"}) + "\n"
                for i in range(3)))
        (run / "mindcraft" / "mindcraft_main.jsonl").write_text(json.dumps(
            {"t_wall": 1, "agent": "Emily", "event": "agent_process_exit", "code": 1}) + "\n")
        t = D.DecisionTailer(run / "mindcraft")
        t.poll()
        check(t.counts == {"Emily": 3, "Kenji": 3} and t.all_reached(["Emily", "Kenji"], 3),
              f"decision counter reads mindcraft/<name>.jsonl, not mindcraft_main.jsonl {t.counts}")
        check([p.name for p in C.gzip_targets(run)] == ["Emily.jsonl", "Kenji.jsonl"], "gzip targets: named agent logs")
        secret = "sk-ant-FAKE-names-1234567890"
        with open(run / "mindcraft" / "Kenji.jsonl", "a") as f:
            f.write(json.dumps({"event": "llm_call", "error": secret}) + "\n")
        import api_kit
        hits = C.scan_paths([run], secret, api_kit.scan_for_secret)
        check(len(hits) == 1 and hits[0].endswith("Kenji.jsonl"), f"key scan finds the key in a named agent log {hits}")
        sys.path.insert(0, str(BENCH / "viewer"))
        import recindex
        src_files = recindex.source_files(run)
        check(sorted(src_files["agents"]) == ["Emily", "Kenji"], f"viewer indexes named agent logs {sorted(src_files['agents'])}")
    import run_world as RW
    cfg = RW.recorder_config("w1__base", 7, Path("/tmp/x"), ["Emily", "Kenji"], RW.DEFAULT_SETUP, {}, ["Watcher"])
    import re as _re
    rx = _re.compile(cfg["players"]["allow_regex"])
    check(cfg["players"]["agents"] == ["Emily", "Kenji"] and rx.search("Emily") and rx.search("Kenji")
          and not rx.search("agent_01") and not rx.search("Emil") and not rx.search("Emilyx"),
          f"recorder: named agents are admitted by exact name only ({cfg['players']['allow_regex']})")
    cfg = RW.recorder_config("w1__base", 7, Path("/tmp/x"), ["agent_01"], RW.DEFAULT_SETUP, {}, [])
    check(cfg["players"]["allow_regex"] == "^agent_\\d{2}$", "agent_NN runs keep the old name gate")


class FakePaper:
    """Answers `time query` like Paper's console, synchronously; the test moves the clock."""

    def __init__(self):
        self.gametime = 1000
        self.daytime_abs = 5 * 24000 + 23000   # day 5, 23000
        self.probe = None
        self.frozen = False
        self.sent = []

    def send(self, cmd: str) -> None:
        self.sent.append(cmd)
        if self.frozen:
            return
        q = cmd.split()[-1]
        v = {"day": self.daytime_abs // 24000, "daytime": self.daytime_abs % 24000, "gametime": self.gametime}[q]
        self.probe.on_line(f"[12:00:00 INFO]: The time is {v}")

    def tick(self, n: int) -> None:
        self.gametime += n
        self.daytime_abs += n


def test_clock() -> None:
    print("common/halt_watch.py: the game clock")
    clk = [1000.0]
    fp = FakePaper()
    pr = HW.TimeProbe(fp.send, 10, clock=lambda: clk[0])
    fp.probe = pr
    s0 = pr.probe(timeout=1)
    check(s0["abs"] == 5 * 24000 + 23000 and s0["day"] == 5 and s0["daytime"] == 23000 and s0["gametime"] == 1000
          and fp.sent == ["time query day", "time query daytime", "time query gametime"],
          "absolute day time = day x 24000 + daytime; the three queries in turn")
    fp.tick(1000)                    # crosses midnight into day 6
    s1 = pr.probe(timeout=1)
    check(s1["abs"] - s0["abs"] == 1000 and s1["day"] == 6, "crossing a day boundary counts the ticks, not the day digits")
    check(not HW.game_days_reached(s0["abs"], s1["abs"], 0.05) and HW.game_days_reached(s0["abs"], s1["abs"], 1000 / 24000),
          "fractional days: 0.05 d = 1200 ticks not reached at 1000; 1000/24000 d reached")
    fp.daytime_abs = (fp.daytime_abs // 24000 + 1) * 24000    # everyone slept: the night is skipped
    s2 = pr.probe(timeout=1)
    check(HW.game_days_reached(s0["abs"], s2["abs"], 0.9 * (s2["abs"] - s0["abs"]) / 24000)
          and s2["gametime"] == s1["gametime"], "a skipped night advances the day time (counted), not the game time")
    pr.on_line("[12:00:00 INFO]: The time is 77")
    pr.on_line("[12:00:00 INFO]: <Emily> The time is 5")
    check(pr.stray == 1, "a reply with no query outstanding is ignored (counted as stray); chat lines never match")
    fp.frozen = True
    check(pr.probe(timeout=0.3) is None, "no reply within the timeout: no sample")
    check(HW.parse_time_reply("[12:00:00 INFO]: The time is -5") == -5 and HW.parse_time_reply("x The time is 5") is None,
          "reply parsing")
    import threading
    import time as _t
    fp2 = FakePaper()

    def send_async(cmd):   # replies come from another thread, a little later, like Paper's console reader
        fp2.sent.append(cmd)
        if not fp2.frozen:
            q = cmd.split()[-1]
            v = {"day": fp2.daytime_abs // 24000, "daytime": fp2.daytime_abs % 24000, "gametime": fp2.gametime}[q]
            threading.Timer(0.01, lambda: pr2.on_line(f"[12:00:00 INFO]: The time is {v}")).start()
    pr2 = HW.TimeProbe(send_async, 0.05)
    pr2.start()
    t_end = _t.time() + 5
    while len(pr2.samples) < 3 and _t.time() < t_end:
        fp2.tick(20)
        _t.sleep(0.05)
    fp2.frozen = True
    _t.sleep(0.3)
    n_frozen = len(pr2.samples)
    t0 = _t.time()
    pr2.stop()
    check(n_frozen >= 3 and _t.time() - t0 < 2 and not pr2._thread.is_alive()
          and all(b["gametime"] >= a["gametime"] for a, b in zip(pr2.samples, pr2.samples[1:])),
          f"the probe thread samples every poll_s with replies from another thread, waits while Paper is silent, "
          f"and stops promptly ({n_frozen} samples)")


def test_detectors() -> None:
    print("common/halt_watch.py: the detectors")
    clk = [10000.0]
    fp = FakePaper()
    pr = HW.TimeProbe(fp.send, 10, clock=lambda: clk[0])
    fp.probe = pr
    hw = HW.HaltWatch({"freeze_s": 60, "tps_min": 15, "tps_low_s": 300}, ["Emily", "Kenji"], ["Watcher"],
                      clock=lambda: clk[0])
    pr.started_wall = clk[0]
    pr.probe(timeout=1)
    for _ in range(30):            # 20 TPS for 5 min
        clk[0] += 10
        fp.tick(200)
        pr.probe(timeout=1)
        hw.clock_probe(pr, clk[0])
    check(hw.first is None and hw.v["paper_freeze"]["verdict"] == "ok" and hw.v["low_tps"]["verdict"] == "ok",
          "20 TPS: no freeze, no low TPS")
    for _ in range(29):            # 10 TPS for 290 s: not yet
        clk[0] += 10
        fp.tick(100)
        pr.probe(timeout=1)
        hw.clock_probe(pr, clk[0])
    check(hw.first is None, "10 TPS for 290 s: not yet")
    clk[0] += 10
    fp.tick(100)
    pr.probe(timeout=1)
    hw.clock_probe(pr, clk[0])
    check(hw.first and hw.first[0] == "low_tps", f"10 TPS for 300 s: low_tps {hw.first}")
    hw2 = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    fp.frozen = True
    hw2.clock_probe(pr, clk[0] + 59)
    check(hw2.first is None, "59 s without a reply: not frozen")
    hw2.clock_probe(pr, clk[0] + 60)
    check(hw2.first and hw2.first[0] == "paper_freeze", "60 s without a console reply: paper_freeze")
    fp.frozen = False
    hw3 = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    for i in range(7):             # replies keep coming but the game time stands still
        clk[0] += 10
        pr.probe(timeout=1)
        hw3.clock_probe(pr, clk[0])
    check(hw3.first and hw3.first[0] == "paper_freeze" and "stuck" in hw3.first[1], "game time stuck for 60 s: paper_freeze")

    def call(a, t, ok=True, err=None, aborted=False):
        return {"event": "llm_call", "agent": a, "t_wall": t, "ok": ok, "error": err, "aborted": aborted}
    hw = HW.HaltWatch(None, ["Emily", "Kenji"], clock=lambda: clk[0])
    t = clk[0]
    hw.agent_records([call("Emily", t, False, "HTTP 529 overloaded"), call("Emily", t + 5, True)])
    hw.check(t + 1000)
    check(hw.first is None, "a single failed call that is retried successfully: not an error")
    hw.agent_records([call("Kenji", t, False, "timeout"), call("Kenji", t + 100, False, "timeout"),
                      call("Kenji", t + 200, aborted=True, ok=False)])
    hw.check(t + 299)
    check(hw.first is None, "failed calls for 299 s: not yet")
    hw.check(t + 300)
    check(hw.first and hw.first[0] == "llm_failing" and "Kenji" in hw.first[1], "one agent's calls failing for 5 min: llm_failing")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.agent_records([call("Emily", t, False, "400 Your credit balance is too low to access the Anthropic API")])
    check(hw.check(t) and hw.first[0] == "api_credit", "credit balance: api_credit at once")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.agent_records([call("Emily", t, False, "x")])
    hw.check(t + 10000)
    check(hw.first is None, "one failed call alone (min 2 calls) does not trip llm_failing")

    main_exit = {"event": "agent_process_exit", "agent": "Emily", "t_wall": t + 1, "code": 1, "signal": None}
    main_restart = {"event": "agent_process_restart", "agent": "Emily", "t_wall": t + 1.1}
    ck = {"event": "clean_kill", "agent": "Emily", "t_wall": t, "msg": "Code execution refused stop after 25 seconds"}
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.agent_records([ck])
    hw.main_records([main_exit, main_restart])
    check(hw.check(t + 2) and hw.first[0] == "agent_exit" and hw.counts["agent_exits"] == 1
          and hw.counts["agent_restarts"] == 1 and "refused stop" in hw.first[1],
          "an agent process exit (and Mindcraft's restart): agent_exit, with the clean_kill reason")
    hw = HW.HaltWatch({"agent_exit_exempt": ["Code execution refused stop"]}, ["Emily"], clock=lambda: clk[0])
    hw.agent_records([ck])
    hw.main_records([main_exit, main_restart])
    hw.recorder_records([{"type": "quit", "t": int((t + 0.5) * 1000), "player": {"name": "Emily"}, "observer": False}])
    check(hw.check(t + 100) is None and hw.v["agent_exit"]["verdict"] == "exempt" and hw.counts["agent_exits_exempt"] == 2,
          "an exit whose clean_kill reason is listed in agent_exit_exempt (and its quit) does not trip")
    hw = HW.HaltWatch({"agent_exit_exempt": ["Code execution refused stop"]}, ["Emily"], clock=lambda: clk[0])
    hw.main_records([{"event": "agent_process_exit", "agent": "Emily", "t_wall": t, "code": None, "signal": "SIGKILL"}])
    check(hw.check(t) and hw.first[0] == "agent_exit", "an exit without a listed clean_kill reason (SIGKILL) trips")
    hw = HW.HaltWatch(None, ["Emily"], ["Watcher"], clock=lambda: clk[0])
    hw.recorder_records([{"type": "quit", "t": int(t * 1000), "player": {"name": "Watcher"}, "observer": True},
                         {"type": "quit", "t": int(t * 1000), "player": {"name": "emily"}, "observer": False}])
    check(hw.check(t + 29) is None and hw.check(t + 30)[0] == "agent_quit", "an agent quit with no exempt exit: agent_quit "
          "after the grace; an observer quit is ignored")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.recorder_records([{"type": "stats", "dropped": 0, "written": 10}])
    check(hw.check(t) is None and hw.v["recorder_dropped"]["verdict"] == "ok", "stats dropped 0: ok")
    hw.recorder_records([{"type": "stats", "dropped": 3, "written": 10}])
    check(hw.check(t)[0] == "recorder_dropped", "stats dropped 3: recorder_dropped")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.recorder_counters({"written": 5, "dropped": 1})
    check(hw.first[0] == "recorder_dropped", "final counters with drops: recorder_dropped")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.poll_tick(100.0, 50.0)
    hw.poll_tick(102.0, 52.0)
    check(hw.first is None and hw.v["slept"]["verdict"] == "ok", "a normal 2 s poll: ok")
    hw.poll_tick(200.0, 54.0)
    check(hw.first and hw.first[0] == "slept", "a 98 s wall-clock jump (monotonic 2 s): slept")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.power(0, lambda: None)
    check(hw.v["power"]["verdict"] == "not_checked" and hw.first is None, "power unknown: not_checked")
    hw.power(30, lambda: {"ac": False, "pct": 5})
    check(hw.first is None, "power is checked at most every 60 s")
    # Q71 (2026-11-28): running on battery is not an error; a battery below 10% is
    hw.power(61, lambda: {"ac": True, "pct": 100})
    check(hw.first is None and hw.v["power"]["verdict"] == "ok", "on AC: ok")
    hw.power(122, lambda: {"ac": False, "pct": 63})
    hw.power(183, lambda: {"ac": False, "pct": 11})
    check(hw.first is None and hw.v["power"]["verdict"] == "ok" and hw.counts["on_battery_checks"] == 2
          and hw.battery_min_seen_pct == 11 and "ran on battery" in str(hw.v["power"]["detail"]),
          f"on battery at 63% then 11%: not an error, recorded ({hw.v['power']['detail']})")
    hw.power(244, lambda: False)
    check(hw.first is None, "on battery with an unknown charge (old-style False): not an error")
    hw.power(305, lambda: {"ac": False, "pct": 9})
    check(hw.first and hw.first[0] == "power" and "9%" in hw.first[1] and "< 10%" in hw.first[1],
          f"a battery below 10%: power trips ({hw.first})")
    hw = HW.HaltWatch({"battery_min_pct": 25}, ["Emily"], clock=lambda: clk[0])
    hw.power(0, lambda: {"ac": False, "pct": 20})
    check(hw.first and hw.first[0] == "power", "halt.battery_min_pct moves the limit (25%: 20% trips)")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.power(0, lambda: {"ac": None, "pct": 50})
    check(hw.first is None and hw.v["power"]["verdict"] == "not_checked", "power source unknown: not_checked")
    import benchlib as BL
    check(BL.parse_pmset_batt("Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t8%; discharging; "
                              "0:20 remaining present: true") == {"ac": False, "pct": 8}
          and BL.parse_pmset_batt("Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; charged;")
          == {"ac": True, "pct": 100} and BL.parse_pmset_batt("Now drawing from 'AC Power'\n") == {"ac": True, "pct": None}
          and BL.parse_pmset_batt("") == {"ac": None, "pct": None}, "pmset -g batt parsing (battery, AC, no battery, none)")
    check(HW.config({})["battery_min_pct"] == 10.0 and "battery_min_pct" in C.HALT_KEYS
          and not any("battery_min_pct" in e for e in vc(dict(CYCLE, halt={"battery_min_pct": 10}))[1]),
          "battery_min_pct: default 10, a campaign halt key")
    hw = HW.HaltWatch({"min_free_gb": 5}, ["Emily"], clock=lambda: clk[0])
    hw.disk(0, lambda: 20.0)
    hw.disk(61, lambda: 4.0)
    check(hw.first and hw.first[0] == "disk", "free disk below min_free_gb: disk")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.server(True)
    hw.mindcraft(None)
    hw.write_error(None)
    check(hw.first is None and set(hw.verdicts()) == set(HW.DETECTORS), "every detector has a verdict")
    hw.mindcraft(1)
    check(hw.first[0] == "mindcraft_exit", "Mindcraft main process exit: mindcraft_exit")
    hw = HW.HaltWatch(None, ["Emily"], clock=lambda: clk[0])
    hw.write_error("disk full")
    hw.server(False)
    check(hw.first[0] == "recorder_write_error" and hw.v["paper_exit"]["verdict"] == "tripped",
          "WRITE_ERROR and a Paper exit both trip; the first is reported")


# --------------------------------------------------------------------------------------------- parallel worlds
def test_parallel() -> None:
    print("parallel worlds (Q37): schema, ports, slots, budget reservations, concurrent ledger, halt across worlds")
    import threading
    n, errs = vc(dict(CYCLE, parallel={"worlds": 3}))
    check(not errs and C.parallel_worlds(n) == 3, f"cycle mode with parallel.worlds 3 is valid {errs}")
    check(C.parallel_worlds(vc(CYCLE)[0]) == 1 and C.parallel_worlds({}) == 1, "no parallel key: 1 world at a time")
    for bad, want in ((dict(CYCLE, parallel={"worlds": 0}), "parallel:"), (dict(CYCLE, parallel={"worlds": 9}), "parallel:"),
                      (dict(CYCLE, parallel={"worlds": True}), "parallel:"), (dict(CYCLE, parallel=2), "parallel:"),
                      (dict(CYCLE, parallel={"worlds": 2, "x": 1}), "parallel:"),
                      (dict(BASE, parallel={"worlds": 2}), "only in cycle mode")):
        check(any(want in e for e in vc(bad)[1] + v(bad)[1]), f"refused: {bad.get('parallel')} ({want})")
    check(not v(dict(BASE, parallel={"worlds": 1}))[1], "a block campaign may say parallel.worlds 1")
    # ports: preferred base + slot - 1; busy, reserved and already-given ports are skipped; MC and MindServer distinct
    busy = {25566, 8081}
    al = C.allocate_ports(3, 25565, 8080, lambda p_: p_ not in busy)
    mc = [x["mc_port"] for x in al]
    ms = [x["mindserver_port"] for x in al]
    check(mc == [25565, 25567, 25568] and ms == [8080, 8082, 8083] and [x["slot"] for x in al] == [1, 2, 3],
          f"ports: slot s prefers base + s - 1, busy ones skipped (mc {mc}, mindserver {ms})")
    al = C.allocate_ports(2, 8080, 8080, lambda p_: True)
    allp = [x["mc_port"] for x in al] + [x["mindserver_port"] for x in al]
    check(len(set(allp)) == 4, f"Minecraft and MindServer ports never share a number ({allp})")
    al = C.allocate_ports(2, 1233, 18633, lambda p_: True, reserved={18634})
    check(1234 not in [x["mc_port"] for x in al] and 18633 not in [x["mindserver_port"] for x in al]
          and 18634 not in [x["mindserver_port"] for x in al],
          f"LM Studio's 1234 and the mock servers' ports are never given ({al})")
    try:
        C.allocate_ports(1, 30000, 31000, lambda p_: False, max_scan=5)
        check(False, "no free port: an error")
    except RuntimeError as e:
        check("no free port" in str(e), "no free port within max_scan: RuntimeError")
    # the length cycle with worlds in flight: the lowest slot no finished or running world holds
    n, _ = vc(dict(CYCLE, parallel={"worlds": 3}))
    recs: list = []
    st = C.cycle_state(n, recs, POOL8, in_flight=[{"world": "w0001", "slot": 0}])
    check((st["slot"], st["length_days"], st["world"]) == (1, 25, "w0002"),
          "w0001 runs slot 0 (start record not written yet): the next world is w0002 in slot 1 (25 days)")
    fl = [{"world": "w0001", "slot": 0}, {"world": "w0002", "slot": 1}]
    st = C.cycle_state(n, recs, POOL8, in_flight=fl)
    check((st["slot"], st["length_days"], st["world"]) == (2, 50, "w0003"), "two in flight: w0003 in slot 2 (50 days)")
    led_world(recs, "w0002", "done", 25, 1.0, slot=1)
    st = C.cycle_state(n, recs, POOL8, in_flight=[{"world": "w0001", "slot": 0}, {"world": "w0003", "slot": 2}])
    check((st["slot"], st["length_days"], st["world"]) == (3, 10, "w0004"),
          "slot 1 finished first: the next world takes slot 3 (10 days); finishing order does not matter")
    # halt across worlds: w0001 (slot 0) failed, w0003 (slot 2) was stopped_by_halt; both excluded
    led_world(recs, "w0001", "excluded", 10, 0.5, slot=0)
    recs.append({"batch": 1, "cell": "w0003__base", "world_id": "w0003", "attempt": 1, "event": "start", "kind": "cell",
                 "slot": 2, "length_days": 50})
    recs.append({"batch": 1, "cell": "w0003__base", "world_id": "w0003", "attempt": 1, "event": "end",
                 "status": "excluded", "stop_reason": "stopped_by_halt", "stopped_by_halt": True, "kind": "cell",
                 "slot": 2, "length_days": 50, "exclusion_policy": C.STOPPED_BY_HALT_POLICY})
    st = C.cycle_state(n, recs, POOL8)
    check((st["slot"], st["length_days"], st["world"]) == (0, 10, "w0004") and len(st["excluded"]) == 2
          and {"w0001", "w0003"} <= set(st["used"]),
          "resume after a halt: the failed world's and the stopped_by_halt world's slots are free again; slot 0 "
          "(10 days) goes to the next unused pool world w0004; neither excluded world runs again")
    st2 = C.cycle_state(n, recs, POOL8, in_flight=[{"world": "w0004", "slot": 0}])
    st3 = C.cycle_state(n, recs, POOL8, in_flight=[{"world": "w0004", "slot": 0}, {"world": "w0005", "slot": 2}])
    check((st2["slot"], st2["world"]) == (2, "w0005") and (st3["slot"], st3["world"]) == (3, "w0006"),
          "then slot 2 (50 days, w0005), then slot 3 (w0006): the cycle stays in order")
    check(C.STOPPED_BY_HALT_POLICY.startswith("excluded:") and "not counted as errors" in C.STOPPED_BY_HALT_POLICY,
          "the stopped_by_halt choice: excluded (interrupted), not an error")
    # budget: every running world reserves its projection minus its spend so far
    go, res, msg = C.reserve_decision(10.0, [8.0, 3.0 - 1.0], 5.0, 30.0)
    check(go and abs(res - 10.0) < 1e-9 and "reserved for 2 running" in msg, f"fits: $10 + $10 reserved + $5 <= $30 ({msg})")
    go, res, msg = C.reserve_decision(10.0, [8.0, 2.0], 13.0, 30.0)
    check(not go and "the next world needs" in msg, f"does not fit while others run: $10 + $10 + $13 > $30 ({msg})")
    go, res, _ = C.reserve_decision(10.0, [-4.0], 19.0, 30.0)
    check(go and res == 0.0, "a world that spent more than its projection reserves 0 (its spend is already counted)")
    # the ledger from several threads at once: every line whole, nothing lost
    with tempfile.TemporaryDirectory() as td:
        led = Path(td) / "campaign_ledger.jsonl"

        def writer(i: int) -> None:
            for j in range(200):
                C.ledger_append(led, {"batch": 1, "cell": f"w{i:04d}__base", "world_id": f"w{i:04d}", "attempt": 1,
                                      "event": "start" if j == 0 else "note", "kind": "cell", "j": j,
                                      "pad": "x" * 3000})
        ths = [threading.Thread(target=writer, args=(i,)) for i in range(1, 7)]
        [t.start() for t in ths]
        [t.join() for t in ths]
        raw = led.read_bytes().split(b"\n")
        rr = C.ledger_read(led)
        check(len(rr) == 1200 and all(json.loads(x) for x in raw if x) and len(raw) == 1201
              and {r["cell"] for r in rr} == {f"w{i:04d}__base" for i in range(1, 7)},
              f"6 threads x 200 records of ~3 kB: {len(rr)} whole lines, none torn or lost")
        st = C.replay(rr)
        check(all(x["open"] == 1 for x in st.values()) and len(C.cycle_state(n, rr, POOL8)["open"]) == 6,
              "replay of the concurrent ledger: six open attempts (six worlds running at once)")


# --------------------------------------------------------------------------------------------- capacity ramp
def _cap_meta(tps=20.0, decisions=200, k=2, wall=1200.0, status="ok", reason="game_days_reached", trips=(),
              restarts=0):
    verd = {d: {"verdict": "ok"} for d in HW.DETECTORS}
    for t in trips:
        verd[t] = {"verdict": "tripped", "detail": "x"}
    return {"status": status, "k": k, "stop": {"reason": reason, "wall_s": wall,
                                               "decisions_at_stop": {f"a{i}": decisions // k for i in range(k)}},
            "clock_at_agents_start": {"wall": 1000.0, "gametime": 5000},
            "clock_at_stop": {"wall": 1000.0 + wall, "gametime": 5000 + int(tps * wall)},
            "halt": {"verdicts": verd, "counts": {"agent_exits": restarts, "agent_restarts": 0}, "tps_min_seen": tps - 1}}


def _cap_calls(n=100, n429=0, n529=0, lat=1.0):
    out = [{"event": "llm_call", "ok": True, "latency_s": lat, "t_wall": i} for i in range(n)]
    for i in range(n429):
        out[i]["http_errors"] = [429]
    for i in range(n429, n429 + n529):
        out[i]["http_errors"] = [529, 529]
    return out


def test_day_length() -> None:
    print("day length (world_setup.day_length_factor, 2026-11-29): validation, wall times, costs, clock, detectors")
    for bad, want in (({"day_length_factor": 0.5}, "day_length_factor: a number 1..100"),
                      ({"day_length_factor": 101}, "day_length_factor: a number 1..100"),
                      ({"day_length_factor": "2"}, "day_length_factor: a number 1..100"),
                      ({"day_length_factor": True}, "day_length_factor: a number 1..100"),
                      ({"day_length_factor": 2, "gamerules": {"advance_time": True}}, "advance_time cannot be set"),
                      ({"day_length_factor": 2, "gamerules": {"minecraft:advance_time": False}},
                       "advance_time cannot be set")):
        c = copy.deepcopy(CYCLE)
        c["world_setup"] = C._merge(c.get("world_setup") or {}, bad)
        errs = vc(c)[1]
        check(any(want in e for e in errs), f"refused: world_setup {json.dumps(bad)} ({errs[:2]})")
    c = copy.deepcopy(CYCLE)   # the conflict also when it comes from merging a condition over the base
    c["world_setup"] = C._merge(c.get("world_setup") or {}, {"gamerules": {"advance_time": True}})
    c["conditions"] = [{"name": "base", "settings": {}, "world_setup": {"day_length_factor": 3}}]
    check(any("(merged)" in e and "advance_time" in e for e in vc(c)[1]), "refused: the conflict after the merge")
    c = copy.deepcopy(CYCLE)
    c["world_setup"] = C._merge(c.get("world_setup") or {}, {"day_length_factor": 1, "gamerules": {"advance_time": False}})
    check(not vc(c)[1], "factor 1 is the vanilla clock: advance_time may be set as before")
    check(C.day_length_factor({}) == 1.0 and C.day_length_factor(None) == 1.0
          and C.day_length_factor({"day_length_factor": 2}) == 2.0 and C.day_length_factor({"day_length_factor": 1.5}) == 1.5
          and C.min_per_game_day(2) == 40 and C.min_per_game_day() == 20,
          "day_length_factor(): absent = 1; min_per_game_day = 20 x f")
    check(C.world_hours(10) == 10 / 3 and C.world_hours(10, 2) == 20 / 3
          and C.max_wall_s_for(10, 1.5) == 1.5 * 10 * 1200 and C.max_wall_s_for(10, 1.5, 2) == 1.5 * 10 * 2400,
          "world_hours / max_wall_s_for scale with the factor (max_wall_factor of the slowed day)")
    c = copy.deepcopy(CYCLE)
    c["world_setup"] = C._merge(c.get("world_setup") or {}, {"day_length_factor": 2})
    n2, errs = vc(c)
    n1, _ = vc(CYCLE)
    cell = C.cycle_cell(n2, "w0001", 0, 10)
    check(not errs and cell["day_length_factor"] == 2.0 and cell["max_wall_s"] == 1.5 * 10 * 40 * 60
          and cell["world_setup"]["day_length_factor"] == 2 and C.cycle_cell(n1, "w0001", 0, 10)["day_length_factor"] == 1.0,
          f"cycle cell at factor 2: max wall 1.5 x 10 x 40 min = {cell['max_wall_s'] / 3600:g} h; the setup carries the factor {errs}")
    u1, _ = C.project_world_usd(n1, 10, [])
    u2, src = C.project_world_usd(n2, 10, [])
    check(abs(u2 - 2 * u1) < 1e-9 and "6.67 h" in src, f"prior projection doubles: ${u1:.2f} -> ${u2:.2f} ({src})")
    recs: list = []
    led_world(recs, "w0001", "done", 10, 5.0)
    recs[-1]["day_length_factor"] = 2.0
    m, _ = C.measured_world_hour_usd(recs)
    check(abs(m - 5.0 / (20 / 3)) < 1e-9, f"measured: $5 over a 10-day world at factor 2 = 6.67 world-hours = ${m:.3f}/h")
    u25, _ = C.project_world_usd(n2, 25, recs)
    check(abs(u25 - 25 * 40 / 60 * m * 1.25) < 1e-9, f"25 days at factor 2 at the measured rate x 1.25 = ${u25:.2f}")
    check(len(C.simulate_cycle(n2)) < len(C.simulate_cycle(n1)), "the same budget buys fewer (twice as long) worlds")
    cost1, cost2 = C.capacity_cost(n1, 3, 1.0), C.capacity_cost(n2, 3, 1.0)
    check(abs(cost2["per_world_usd"] - 2 * cost1["per_world_usd"]) < 1e-9 and cost2["hours_per_world"] == 40 / 60
          and "20/60 x 2 x" in cost2["formula"] and "x 2 x" not in cost1["formula"].split("=")[-2]
          and C.capacity_cell(n2, "w0001", 1, 0, 1.0)["max_wall_s"] == 1.5 * 40 * 60,
          f"capacity ramp at factor 2: per world ${cost2['per_world_usd']:.2f}, 40 min worlds ({cost2['formula']})")
    gd = copy.deepcopy(BASE)
    gd["stop"] = {"game_days": 2, "count": "non_empty", "when": "all"}
    gd["conditions"] = [{"name": "slow", "settings": {}, "world_setup": {"day_length_factor": 3}},
                        {"name": "vanilla", "settings": {}, "world_setup": {}}]
    nb, errs = v(gd)
    cells = {c["condition"]: c for c in C.plan_cells(nb) if c["kind"] == "cell"}
    check(not errs and cells["slow"]["max_wall_s"] == 1.5 * 2 * 60 * 60 and cells["vanilla"]["max_wall_s"] == 1.5 * 2 * 1200
          and abs(cells["slow"]["est_decisions"] - 3 * cells["vanilla"]["est_decisions"]) < 1e-9,
          f"block campaign: each condition's own factor (3 vs 1) sets its max wall and expected decisions {errs}")
    # the game-day stop counts slowed days from the day time: at factor 2, 20 TPS, one day = 48000 game ticks
    clock = {"t": 0.0}
    p = HW.TimeProbe(lambda cmd: None, 10, clock=lambda: clock["t"])
    hw = HW.HaltWatch({}, ["a"], clock=lambda: clock["t"])
    start = HW.abs_day_time(3, 1000)
    reached_at = None
    for i in range(0, 260):   # 10 s polls over 2600 s of wall time at 20 TPS and factor 2
        clock["t"] = 1000.0 + 10 * i
        g = 50000 + 200 * i
        d = start + 100 * i    # 10 day ticks per real second
        p.samples.append({"wall": clock["t"], "day": d // 24000, "daytime": d % 24000, "gametime": g, "abs": d})
        p.last_reply_wall = clock["t"]
        hw.clock_probe(p, clock["t"])
        hw.poll_tick(clock["t"], clock["t"])
        if reached_at is None and HW.game_days_reached(start, d, 1):
            reached_at = 10 * i
    v_ = hw.verdicts()
    check(reached_at == 2400 and not HW.game_days_reached(start, start + 23999, 1),
          f"game-day stop at factor 2: one in-game day reached after {reached_at} s (40 min) of 20 TPS, not before")
    check(v_["paper_freeze"]["verdict"] == "ok" and v_["low_tps"]["verdict"] == "ok" and v_["slept"]["verdict"] == "ok"
          and hw.first is None and abs(hw.tps_min_seen - 20) < 1e-9,
          "no detector trips on the slow day clock (freeze and TPS read the game time: 20 ticks/s)")


def test_capacity() -> None:
    print("capacity ramp (--plan capacity): cost estimate, plan, metrics, stop rules on fake data")
    n, _ = vc(dict(CYCLE, k=10))
    cost = C.capacity_cost(n, 5, 1.0)
    per = 1 * 20 / 60 * 10 * 430 * 0.00056
    check(abs(cost["per_world_usd"] - per) < 1e-9 and cost["worlds"] == 15 and abs(cost["total_usd"] - 15 * per) < 1e-9
          and abs(cost["total_usd"] - 12.04) < 0.01 and [x["est_usd"] for x in cost["steps"]][:2] == [per, 2 * per]
          and abs(cost["steps"][-1]["cum_usd"] - 15 * per) < 1e-9 and "W_max(W_max+1)/2" in cost["formula"],
          f"cost: per world = days x 20/60 h x K x 430 x $0.00056 = ${per:.4f}; W=1..5 = 15 worlds = ${cost['total_usd']:.2f}")
    plan = C.capacity_plan(n, 3, 1.0)
    check([s["w"] for s in plan] == [1, 2, 3] and [[c["world"] for c in s["cells"]] for s in plan]
          == [["w0001"], ["w0001", "w0002"], ["w0001", "w0002", "w0003"]]
          and plan[2]["cells"][2]["cell"] == "w0003__capW3" and plan[2]["cells"][2]["kind"] == "capacity"
          and plan[1]["cells"][1]["slot"] == 1 and plan[0]["cells"][0]["game_days"] == 1.0
          and plan[0]["cells"][0]["settings"]["chat_ingame"] is False,
          "plan: step W runs the first W pool worlds (same seeds every step), cells <world>__capW<W>, kind capacity")
    rules, errs = C.capacity_rules()
    check(not errs and rules["tps_min"] == 19.5 and rules["dpah_drop"] == 0.15 and rules["swap_growth_gb"] == 2.0
          and rules["api_error_share"] == 0.01 and set(rules["pressure_levels"]) == {2, 4}
          and set(rules["detectors_ignored"]) == {"agent_exit", "agent_quit"}, "default rules (Q37)")
    r2, errs = C.capacity_rules({"pressure_levels": [4], "tps_min": 19.0, "bogus": 1, "dpah_drop": "x"})
    check(r2["pressure_levels"] == [4] and r2["tps_min"] == 19.0 and len(errs) == 2, f"rule overrides, bad keys refused {errs}")
    wm = C.world_capacity_metrics(_cap_meta(tps=19.97, decisions=240, k=2, wall=1200.0), _cap_calls(100, 1, 1, 2.0), 0.3)
    check(abs(wm["tps"] - 19.97) < 0.01 and abs(wm["dpah"] - 360.0) < 1e-6 and wm["calls_429_529"] == 2
          and wm["calls"] == 100 and wm["p50_latency_s"] == 2.0 and wm["status"] == "done" and wm["usd"] == 0.3,
          f"world metrics: TPS {wm['tps']:.2f} from the clock readings, 240 decisions / (2 x 1/3 h) = 360/agent-hour, "
          "2 calls with 429/529")
    rows = [{"cpu_pct": "40", "mem_used_gb": "30", "mem_available_gb": "20", "swap_used_gb": "10.0", "pressure_level": "1",
             "rss_java_gb": "3", "rss_node_gb": "2"},
            {"cpu_pct": "60", "mem_used_gb": "35", "mem_available_gb": "15", "swap_used_gb": "11.5", "pressure_level": "2",
             "rss_java_gb": "4", "rss_node_gb": "2.5"}]
    mm = C.machine_metrics(rows, 10.0)
    check(mm["cpu_mean"] == 50 and mm["cpu_max"] == 60 and mm["ram_used_max_gb"] == 35 and mm["swap_growth_gb"] == 1.5
          and mm["pressure_counts"] == {"1": 1, "2": 1}, f"machine metrics {mm}")

    def step(w, worlds, machine=None):
        ws = []
        for i, (meta, calls) in enumerate(worlds):
            x = C.world_capacity_metrics(meta, calls, 0.1)
            x.update({"cell": f"w{i + 1:04d}__capW{w}", "world": f"w{i + 1:04d}"})
            ws.append(x)
        return C.capacity_step(w, ws, machine or C.machine_metrics(rows[:1], 10.0))
    base = step(1, [(_cap_meta(decisions=300), _cap_calls())])
    check(C.capacity_verdict(base, None, rules) == [] and abs(base["dpah_mean"] - 450) < 1e-6,
          f"W=1 healthy: passes {C.capacity_verdict(base, None, rules)}")
    ok2 = step(2, [(_cap_meta(decisions=280), _cap_calls()), (_cap_meta(decisions=270, restarts=2,
                                                                         trips=("agent_exit",)), _cap_calls())])
    check(C.capacity_verdict(ok2, base, rules) == [] and ok2["restarts"] == 2,
          f"W=2: 6-10% fewer decisions and an agent restart (recorded, ignored): passes {C.capacity_verdict(ok2, base, rules)}")
    cases = [
        ("tps", step(2, [(_cap_meta(decisions=300), _cap_calls()), (_cap_meta(tps=19.4, decisions=300), _cap_calls())])),
        ("dpah", step(2, [(_cap_meta(decisions=250), _cap_calls()), (_cap_meta(decisions=250), _cap_calls())])),
        ("memory_pressure", step(2, [(_cap_meta(decisions=300), _cap_calls())] * 2, C.machine_metrics(rows, 10.0))),
        ("swap", step(2, [(_cap_meta(decisions=300), _cap_calls())] * 2,
                      C.machine_metrics([dict(rows[0], swap_used_gb="12.5")], 10.0))),
        ("api_errors", step(2, [(_cap_meta(decisions=300), _cap_calls(100, 2, 1)), (_cap_meta(decisions=300), _cap_calls())])),
        ("detector", step(2, [(_cap_meta(decisions=300, trips=("paper_freeze",)), _cap_calls())])),
        ("world_failed", step(2, [(_cap_meta(decisions=300, status="server exited early", reason="server_exited"),
                                   _cap_calls())])),
    ]
    for rule, st_ in cases:
        got = C.capacity_verdict(st_, base, rules)
        check(any(g.startswith(rule + ":") for g in got), f"stop rule {rule}: {got}")
    st_ = step(2, [(_cap_meta(decisions=300), _cap_calls(100, 1, 0)), (_cap_meta(decisions=300), _cap_calls())])
    check(C.capacity_verdict(st_, base, rules) == [], "1 of 200 calls with a 429 (0.5%) is under the 1% rule")
    st_ = step(2, [(_cap_meta(decisions=258), _cap_calls())] * 2)
    check(C.capacity_verdict(st_, base, rules) == [], "decisions 14% below W=1: under the 15% rule")
    check(C.capacity_verdict(cases[2][1], base, r2) == [], "pressure_levels [4] (override): a warn sample alone passes")
    check(C.capacity_live_stop({"pressure_level": "4", "swap_used_gb": 10.0}, 10.0, rules).startswith("memory pressure")
          and C.capacity_live_stop({"pressure_level": "2", "swap_used_gb": 12.5}, 10.0, rules).startswith("swap grew")
          and C.capacity_live_stop({"pressure_level": "2", "swap_used_gb": 11.0}, 10.0, rules) is None,
          "live stop: critical pressure or > 2 GB swap growth stops a step at once; warn does not")
    tab = C.capacity_table([dict(base, stop_reasons=[]), dict(cases[0][1], stop_reasons=["tps: x"])])
    check(len(tab) == 4 and tab[2].startswith("| 1 | 1/1 |") and tab[2].endswith("| pass |") and "tps: x" in tab[3],
          "summary table: one row per step with the stop rules")
    m, _ = C.measured_world_hour_usd([{"event": "end", "kind": "capacity", "cell": "w1__capW1", "status": "done",
                                       "usd": 0.5, "length_days": 1}], kind="capacity")
    check(abs(m - 1.5) < 1e-9 and C.measured_world_hour_usd([], kind="capacity")[0] is None,
          "measured cost per world-hour of the ramp's finished worlds ($0.50 per 1/3 h = $1.50)")


# --------------------------------------------------------------------------------------------- paths, observers file
def test_paths() -> None:
    print("paths in records relative to BENCH (public-release audit), the observers file")
    import relpaths as RP
    import conditions as CO
    home = str(Path.home())
    b = str(BENCH)
    check(RP.rec_path(f"{b}/research/x.json") == "research/x.json" and RP.rec_path(b) == "."
          and RP.rec_path("/opt/homebrew/bin/java") == "/opt/homebrew/bin/java" and RP.rec_path("rel/x") == "rel/x"
          and RP.rec_path(None) is None, "rec_path: BENCH-relative; system paths and relative paths unchanged")
    if b.startswith(home + "/"):
        out = RP.rec_path(f"{home}/Documents/runs/x")
        check(not out.startswith("/") and home not in out and (BENCH / out).resolve() == Path(f"{home}/Documents/runs/x"),
              f"a home path outside BENCH: relative to BENCH ({out}), no user name")
    obj = {"a": f"{b}/server/world_pool/m1/w0001", "b": [f"{b}/x", 3, None], f"{b}/key": "v",
           "msg": f"could not read {b}/tree/settings.js", "uri": Path(f"{b}/tree/settings.js").as_uri(),
           "sys": "/usr/bin/env", "n": 1.5}
    r = RP.relativize(obj)
    check(r["a"] == "server/world_pool/m1/w0001" and r["b"] == ["x", 3, None] and "key" in r
          and home not in json.dumps(r) and r["sys"] == "/usr/bin/env" and r["n"] == 1.5 and not RP.home_paths(r),
          f"relativize: paths, keys, texts and file:// URIs lose the home folder ({RP.home_paths(r)[:2]})")
    check(RP.scrub_text(f"cd {home}/x && ls") == "cd ~/x && ls" and RP.home_in_text(f"{home}/a")
          and not RP.home_in_text("~/a"), "scrub_text: the home folder as ~ in log lines")
    got = []
    w = RP.relativizing(lambda path, o: got.append(o))
    check(RP.relativizing(w) is w, "relativizing() is idempotent")
    src = {"p": f"{b}/research/optimization/overnight/runs/x/worlds/w1__base/profiles_named/agent_01.json"}
    w(Path("/nowhere/m.json"), src)
    check(got[0]["p"] == "research/optimization/overnight/runs/x/worlds/w1__base/profiles_named/agent_01.json"
          and src["p"].startswith(b), f"the writer writes BENCH-relative paths, the object passed in is unchanged {got}")
    e = CO.embedding_cache_state(BENCH / "mindcraft-ce")
    check(e["dir"] == "mindcraft-ce/bots/_embedding_cache", f"embedding_cache_state: the dir relative to BENCH ({e['dir']})")
    with tempfile.TemporaryDirectory() as td:
        import run_world as RW
        srv = Path(td) / "server_work"
        rec = Path(td) / "worlds" / "w1__base" / "recorder"
        srv.mkdir()
        rec.mkdir(parents=True)
        cfg = RW.recorder_config("w1__base", 7, rec, ["Emily"], RW.DEFAULT_SETUP, {}, [], base_dir=srv)
        od = cfg["output"]["dir"]
        check(od == "../worlds/w1__base/recorder" and (srv / od).resolve() == rec.resolve(),
              f"recorder output.dir relative to the Paper working directory, where the plugin opens it ({od})")
        slot2 = Path(td) / "slots" / "s2" / "server_work"
        slot2.mkdir(parents=True)
        od2 = RW.recorder_config("w1__base", 7, rec, ["Emily"], RW.DEFAULT_SETUP, {}, [], base_dir=slot2)["output"]["dir"]
        check((slot2 / od2).resolve() == rec.resolve() and not od2.startswith("/"), f"... also from a slot's Paper copy ({od2})")
    ms = CO.machine_state()
    txt = json.dumps(ms)
    check("top_cpu_processes" not in ms and set(ms) == {"os", "loadavg", "cpu", "memory", "memory_pressure_level",
                                                         "bench_processes", "other_paper_servers"}
          and set(ms["bench_processes"]) == {"paper_java", "mindcraft_node"} and home not in txt and "/Applications" not in txt,
          f"machine_state: aggregate numbers only, no process names but the bench's own ({sorted(ms)})")
    # the observers file
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "local_observers.json"
        check(C.load_observers_file(f) == ([], []), "a missing observers file: no observer, no error")
        f.write_text(json.dumps({"_comment": "x", "observers": ["Watcher", "Watcher", "Spy_2"]}))
        check(C.load_observers_file(f) == (["Watcher", "Spy_2"], []), "observers file: names, duplicates dropped")
        f.write_text(json.dumps({"observers": ["agent_01"]}))
        check(C.load_observers_file(f)[1], "observers file: agent_NN refused")
        f.write_text("{")
        check(C.load_observers_file(f)[1], "observers file: bad JSON is a problem")
    for bad in ("/abs/local_observers.json", "", 5):
        errs = vc(dict(CYCLE, recorder={"observers_file": bad}))[1]
        check(any("observers_file" in e for e in errs), f"recorder.observers_file {bad!r} refused (must be relative to BENCH)")
    check(not vc(dict(CYCLE, recorder={"observers_file": "research/optimization/overnight/campaigns/local_observers.json"}))[1],
          "recorder.observers_file relative to BENCH is valid")


if __name__ == "__main__":
    test_schema()
    test_order()
    test_ledger()
    test_budget()
    test_files()
    test_decisions()
    test_pool_and_runner()
    test_cycle_schema()
    test_cycle_order()
    test_cycle_budget()
    test_exclusion()
    test_names()
    test_clock()
    test_detectors()
    test_parallel()
    test_capacity()
    test_day_length()
    test_paths()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}")
    sys.exit(1 if FAILS else 0)
