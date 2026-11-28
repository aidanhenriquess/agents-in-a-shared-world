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


if __name__ == "__main__":
    test_schema()
    test_order()
    test_ledger()
    test_budget()
    test_files()
    test_decisions()
    test_pool_and_runner()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}")
    sys.exit(1 if FAILS else 0)
