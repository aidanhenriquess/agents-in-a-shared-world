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
        "max_messages", "craft_fix"}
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
         "recorder": {"observers": ["ObserverName"], "spy_whispers": True}, "flashback": {"enabled": True},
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
          and n["until_budget"] is True and n["budget"]["max_usd_total"] == 250
          and n["budget"]["decisions_per_agent_hour_prior"] == 430 and n["budget"]["usd_per_decision_prior"] == 0.00056
          and n["budget"]["measured_margin"] == 1.25 and n["model"] == "haiku55_high_cache_noex"
          and n["base_settings"] == {"chat_ingame": False} and [c["name"] for c in n["conditions"]] == ["base"]
          and n["recorder"] == {"observers": ["ObserverName"], "spy_whispers": True} and n["flashback"]["enabled"]
          and n["pool"] == "m1" and "draft: STUDY_DESIGN.md open items" in moral["_comment"]
          and C.plan_cells(n) == [], f"campaigns/moral_v1.json is a valid cycle campaign (k 10, [10,25,50], $250, "
                                     f"one condition, pool m1, draft) {errs}")
    ex = json.loads((HERE / "campaigns" / "example_pilot.json").read_text())
    check(ex["world_setup"] == moral["world_setup"], "moral_v1 world_setup = example_pilot.json's")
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
          and c["settings"]["chat_ingame"] is False and c["settings"]["observer_names"] == ["ObserverName"]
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
    draws = [AN.draw(entries, 10, ["ObserverName"]) for _ in range(200)]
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
    with_obs = [{"name": "ObserverName"}] + entries[:3]
    check(all("ObserverName" not in [e["name"] for e in AN.draw(with_obs, 3, ["ObserverName"])[0]] for _ in range(50)),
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
    cfg = RW.recorder_config("w1__base", 7, Path("/tmp/x"), ["Emily", "Kenji"], RW.DEFAULT_SETUP, {}, ["ObserverName"])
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
    hw = HW.HaltWatch({"freeze_s": 60, "tps_min": 15, "tps_low_s": 300}, ["Emily", "Kenji"], ["ObserverName"],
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
    hw = HW.HaltWatch(None, ["Emily"], ["ObserverName"], clock=lambda: clk[0])
    hw.recorder_records([{"type": "quit", "t": int(t * 1000), "player": {"name": "ObserverName"}, "observer": True},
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
    hw.power(30, lambda: False)
    check(hw.first is None, "power is checked at most every 60 s")
    hw.power(61, lambda: False)
    check(hw.first and hw.first[0] == "power", "on battery: power")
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
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}")
    sys.exit(1 if FAILS else 0)
