#!/usr/bin/env python3
"""Offline self-test of the overnight kit (no LM Studio, no server, no model; about 20 s).

  ../../../.venv/bin/python selftest.py

1. analyze.py replays every past Stage B run (tick 20) through its own path (symlinks in a temp folder, read only)
   and must reproduce results/summary.csv exactly for the summary.md columns; the past baseline keeps only
   old-setup runs (a run with extended_commands true or a sub-setting on is left out).
2. The plan order: K10 before K3, models alternating, ON/OFF flipping per pair (ABBA), latency after live trials,
   analysis last; --deadline skips by estimate; --only filters.
3. variants.json: every REST variant uses only keys LM Studio 0.4.28's /api/v1/models/load accepts (the same list
   the mock enforces), and every Mindcraft variant names a setting that exists in the repo's settings.js.
4. A dry run creates no folder.
5. Arms (QUESTIONS.md Q1, Q41, Q58): ON = bench settings with extended_commands true; OFF = extended_commands false and
   every switch of its family set to the old behaviour explicitly (bench.config.json's craft_fix true must not reach
   it); --off-fixes swaps OFF for 'old setup + fixes'. In the repo tree, the OFF arm's gates equal the flag-off
   reference, no setting unknown to the pre-Tier-1 settings.js is on (a made-up one is caught), and its command/skill
   docs equal the pre-Tier-1 docs (node, about 2 s).
6. run_meta condition record (common/conditions.py, Q20) for both bench profiles against the repo tree: every part is
   present, the bench profiles are not stale, ON, OFF and OFF+fixes get different condition_ids, the same settings
   the same id, and the recorded sub-settings equal the code's own gate functions in 5 setting sets.
7. / 8. the Anthropic API model (haiku55) and the fixes from its review.
9. The cache-friendly prompt layout entries (haiku55_cache, haiku55_high_cache; research/optimization/cache-layout.md):
   each is its partner plus params.prompt_layout, the plan and the dry run list them, the profiles carry the param,
   the cost prior is scaled, every model gets its own condition_id, and the analysis pairs the two layouts.
10. The entries without LM Studio (haiku55_high_cache_noex / _fixedex: api_models.json "embedding": null, on_settings
   conversation_examples "none" / "fixed"): each is haiku55_high_cache plus those two keys; the ON arm gets the setting
   and the OFF arm does not; the profiles have no embedding block; a plan of only these needs no LM Studio, its dry run
   names no lms step, prepare_api calls no lms command and no URL, and run_stage_b's preflight through bench_wrappers
   sends no request to LM Studio's URL and runs no lms (a counting listener and a recording lms stand-in; the same
   preflight for haiku55_high_cache does reach them); the condition record has the setting, embedding_available false
   and embedding_configured false, and each entry gets its own condition_id.
11. The 2026-11-27 kit fixes: --plan api defaults to haiku55_high_cache_noex (DEFAULT_API_MODEL); every haiku55_high_cache*
   entry has params timeout_ms 90000 and max_retries 3 (claude.js reads and strips them) and on_settings
   summary_max_in_flight 0; cost_prior holds the measured values (about $0.18 per agent-hour, $0.00056 per decision).
12. Campaign mode: test_campaign.py (campaign.py schema, order, ledger replay and resume, budget skip, gzip; the
   decision counter common/decisions.py; the world runner's recorder config; cycle mode, names, the game clock and
   the error detectors) and a --plan campaign dry run (smoke cell, world blocks with the conditions rotated; a
   condition with extended_commands false is refused).
13. Cycle mode in the kit with fake worlds (no Paper, no agents; run_cell, the spend and the notification are
   stand-ins): the dry run of a cycle campaign; worlds in pool order with the lengths in turn; a world that does not
   end ok is excluded (EXCLUDED, run_meta) and the cycle halts (code 5) with no retry; the resume gives the excluded
   world's slot to the next pool world; the budget ends the campaign before a world that does not fit, counting the
   excluded world's spend; a world found open on resume (the kit was killed) is excluded and its slot reused;
   max_worlds; the names list is pinned; the resume command; the API spend ledger counts an excluded world's calls.
14. Parallel worlds and the capacity ramp in the kit (2026-11-28, Q37; fake worlds and fake Paper copies, no Paper,
   no agents): runner slots (ports free and distinct, a Paper copy and a tree copy per slot, equal by content hash,
   slots.json); the shared Paper lock taken once for several worlds and given back after the last; a world's
   HALT_TRIP line and the monitors: the other running worlds get STOP_REQUEST stopped_by_halt within a poll, the
   failing world does not, the budget breach reaches every game-day world; run_cell classifies a stopped_by_halt world
   (excluded, not an error, the choice recorded) and its own error (excluded, halts); a capacity world is never
   excluded; the scheduler runs two worlds at once, halts both on one error (code 5, the halt record names the error
   world, the stopped_by_halt world and the policy), resumes the freed slots in order, and holds a world back while the
   running worlds' reservations leave no room; records without the home folder (configs, state.json, kit_step, logs,
   the resume command); the capacity dry run (cost estimate, stop rules; nothing created) and a ramp step's metrics
   and verdict from fake run folders.
15. The API relay (api_relay.py; QUESTIONS.md Q76a, 2026-11-28 night) against a fake upstream on loopback (no network,
   no real key): a good request is forwarded unchanged with the real key (never the agent's token or purpose header) and
   its response and headers come back; an upstream 429 keeps retry-after; an unknown token, the real key used as a
   token, another model, another path (count_tokens, models, files, a query string), max_tokens over 16000, stream,
   tools, MCP servers, image / document URLs and a service tier are refused (relay_refused) and never reach the
   upstream; a token sent straight to the API is rejected there; a dead upstream gives a 502; the relay log has agent,
   purpose, status, usage and latency and never the key, a token or a body; api_kit prices the relay's usage
   (run_usd = the larger of llm_call and relay) and counts sandbox walls (agent sandbox_denied records + relay
   refusals); bench_wrappers' shim starts the relay at the Mindcraft start and gives Mindcraft only the dummy key, the
   relay URL and the agents' tokens, and refuses a tree with keys.json or a profile with the key; guard_mock refuses a
   mock profile with a model url (it would bypass the relay).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
import analyze  # noqa: E402
import overnight  # noqa: E402

FAILS: list[str] = []


def check(cond: bool, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


def test_replay() -> None:
    print("1. analysis replay vs results/summary.csv")
    past = {r["run_dir"]: r for r in csv.DictReader(open(BENCH / "results" / "summary.csv")) if r["stage"] == "B" and r["tick_rate"] in ("20", "20.0")}
    with tempfile.TemporaryDirectory() as td:
        night = Path(td) / "replay_night"
        (night / "stageB").mkdir(parents=True)
        for name in past:
            src = BENCH / "results" / "raw" / "stageB" / name
            if src.exists():
                (night / "stageB" / name).symlink_to(src)
        rows = {r["run_dir"]: r for r in analyze.tonight_rows(night)}
    keys = ["decisions_per_agent_hour", "total_calls_per_hour", "p50_latency_s", "p95_latency_s", "p50_prompt_tokens",
            "p50_output_tokens", "parse_failure_rate", "command_failure_rate", "stuck_events", "agent_restarts",
            "discarded_reply_rate", "tps_mean", "swap_growth_gb"]
    n = 0
    for name, p in past.items():
        r = rows.get(name)
        if r is None:
            check(False, f"{name}: not replayed")
            continue
        bad = [k for k in keys if analyze.f(p.get(k)) != analyze.f(r.get(k))]
        n += 1
        if bad:
            check(False, f"{name}: differs in {bad}")
        if r.get("parse_failure_rate_ext") is not None and analyze.f(r.get("parse_failure_rate")) is not None:
            if r["parse_failure_rate_ext"] < analyze.f(r["parse_failure_rate"]) - 1e-9:
                check(False, f"{name}: parse fail+ smaller than parse fail")
    check(n == len(past) and not FAILS, f"{n}/{len(past)} past Stage B runs reproduce summary.csv in {len(keys)} columns")
    # the past baseline keeps only old-setup runs (bench.config.json runs the new setup since 2026-11-25, Q1)
    left: list = []
    kept = analyze.past_rows(BENCH / "results" / "summary.csv", BENCH / "results" / "raw" / "stageB", left)
    check(len(kept) == len(past) and not left, f"past baseline: {len(kept)} old-setup runs kept, none left out {left}")
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td)
        for name, meta in {"new": {"settings_json": {"extended_commands": True}},
                           "fix": {"settings_json": {"extended_commands": False, "craft_fix": True},
                                   "effective_settings": {"sub_settings": {"extended_commands": False, "craft_fix": True}}},
                           "old": {"settings_json": {"extended_commands": False, "craft_fix": False},
                                   "effective_settings": {"sub_settings": {"extended_commands": False, "craft_fix": False}}}}.items():
            (raw / name).mkdir()
            (raw / name / "run_meta.json").write_text(json.dumps(meta))
        got = {n: analyze.past_setup(n, raw) for n in ("new", "fix", "old", "no_record")}
    check(got == {"new": "new", "fix": "old+switches", "old": "old", "no_record": "old"}, f"past run setups {got}")


def test_plan() -> None:
    print("2. plan order and filters")
    pairs = overnight.stage_b_pairs(["qwen36", "andy42"], [3, 10])
    order = [f"{m}-K{k}-{arm}" for m, k, arms in pairs for arm in arms]
    check(order == ["qwen36-K10-on", "qwen36-K10-off", "andy42-K10-off", "andy42-K10-on",
                    "qwen36-K3-on", "qwen36-K3-off", "andy42-K3-off", "andy42-K3-on"], f"live trial order {order}")
    ap = argparse.Namespace(plan="full", models="qwen36,andy42", ks="3,10", arms="on,off", measure_min=30, warmup_min=5,
                            sim_min=12, sim_warmup_min=3, latency_ks="1 10", latency_configs="A B C", cooldown_s=60,
                            variants="", only=None, deadline=None, mock=None, lms_bin="/bin/echo", resume=None, out=None,
                            label=None, draft_model=None)
    kit = overnight.Kit(ap)
    names = [s.name for s in kit.build_plan()]
    check(names[:8] == [f"B-{x}" for x in order] and names[8:] == ["L-qwen36", "L-andy42", "analysis"], f"full plan {names}")
    ap.only = "B-andy42-K10-on,L-andy42"
    check([s.name for s in overnight.Kit(ap).build_plan()] == ["B-andy42-K10-on", "L-andy42", "analysis"], "--only filter")
    ap.only, ap.plan, ap.variants = None, "core", "andy42_flash_attention,summary_cap_off"
    names = [s.name for s in overnight.Kit(ap).build_plan()]
    check("V-andy42_flash_attention-B-K10-on" in names and "V-andy42_flash_attention-probe" in names
          and "S-qwen36-summary_cap_off" in names and "L-qwen36" not in names, f"core + variants {names}")
    est = overnight.Kit(ap).est_stage_b()
    check(2400 <= est <= 2500, f"live trial estimate {est:.0f} s (bench windows 300 + 1800 s + load/cool-down/server)")


def test_variants() -> None:
    print("3. variants.json")
    v = json.loads((HERE / "variants.json").read_text())
    mock = (HERE / "mock" / "mock_lmstudio.mjs").read_text()
    allowed = set(re.findall(r"'([a-z_]+)'", mock[mock.index("REST_LOAD_KEYS"): mock.index("]);", mock.index("REST_LOAD_KEYS"))]))
    for name, spec in v["lmstudio"].items():
        if spec["load"] == "rest":
            check(set(spec["rest"]) <= allowed, f"{name}: REST keys {sorted(spec['rest'])} accepted by LM Studio 0.4.28's load schema")
        for r in spec["runs"]:
            check(r[0] in ("stageB", "probe"), f"{name}: run kind {r[0]}")
    settings = (BENCH / "mindcraft-ce" / "settings.js").read_text()
    for name, spec in v["mindcraft_sim"].items():
        for k in spec["settings"]:
            check(f'"{k}"' in settings, f"{name}: setting {k} exists in settings.js")


def test_dry_run() -> None:
    print("4. dry run creates nothing")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "should_not_exist"
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--out", str(out)], capture_output=True, text=True)
        check(r.returncode == 0 and "total ~" in r.stdout and not out.exists(), "dry run printed a plan and created no folder")


def _ns(**kw) -> argparse.Namespace:
    base = dict(plan="core", models="qwen36,andy42", ks="3,10", arms="on,off", measure_min=30, warmup_min=5, sim_min=12,
                sim_warmup_min=3, latency_ks="1 10", latency_configs="A B C", cooldown_s=60, variants="", only=None,
                deadline=None, mock=None, lms_bin="/bin/echo", resume=None, out=None, label=None, draft_model=None,
                settings_json=None, on_settings_json=None, tree=None, off_fixes=False, off_fixes_switches=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_arms() -> None:
    print("5. arms: ON, pure OFF baseline, OFF+fixes")
    sys.path.insert(0, str(BENCH / "common"))
    import conditions as C
    cfg = json.loads((BENCH / "bench.config.json").read_text())
    so = cfg["mindcraft"]["settings_overrides"]
    check(so.get("extended_commands") is True and so.get("craft_fix") is True,
          "bench.config.json: extended_commands true (Q1) and craft_fix true (Q41)")
    kit = overnight.Kit(_ns())
    on, off = kit.arm_overrides("on"), kit.arm_overrides("off")
    rules = C.sub_setting_rules(overnight.REPO)
    switches = sorted(k for k, r in rules.items() if r in ("follows", "unless_false", "default_false"))
    check(on.get("extended_commands") is True and on.get("craft_fix") is True, "ON: extended_commands and craft_fix true")
    check(off.get("extended_commands") is False and all(off.get(k) is False for k in switches)
          and all(off.get(k) == v for k, v in C.BASELINE_VALUES.items()),
          f"OFF: extended_commands false and {len(switches)} switches false {switches}, {C.BASELINE_VALUES}")
    eff = C.effective_sub_settings({**off}, rules)
    check(not [k for k, v in eff.items() if v is True], "OFF: no effective sub-setting on")
    pairs = overnight.stage_b_pairs(["qwen36", "andy42"], [10], ["on", "off_fixes"])
    check([p[2] for p in pairs] == [["on", "off_fixes"], ["off_fixes", "on"]], f"--off-fixes ABBA order {pairs}")
    kf = overnight.Kit(_ns(off_fixes=True, ks="10"))
    names = [s.name for s in kf.build_plan()]
    check(names == ["B-qwen36-K10-on", "B-qwen36-K10-off_fixes", "B-andy42-K10-off_fixes", "B-andy42-K10-on", "analysis"],
          f"--off-fixes plan {names}")
    fx = kf.arm_overrides("off_fixes")
    check(fx.get("extended_commands") is False and all(fx.get(k) is True for k in C.FIX_SWITCHES)
          and all(fx.get(k) is False for k in switches if k not in C.FIX_SWITCHES),
          f"OFF+fixes: old setup with {C.FIX_SWITCHES} on, every other switch off")
    ks = overnight.Kit(_ns(off_fixes=True, off_fixes_switches="craft_fix"))
    fx1 = ks.arm_overrides("off_fixes")
    check(fx1.get("craft_fix") is True and fx1.get("movement_fixes") is False, "--off-fixes-switches craft_fix")
    three = [s.name for s in overnight.Kit(_ns(arms="on,off,off_fixes", ks="10", models="qwen36")).build_plan()]
    check(three == ["B-qwen36-K10-on", "B-qwen36-K10-off", "B-qwen36-K10-off_fixes", "analysis"], f"three arms {three}")
    known = set(C.settings_defaults(overnight.PRE_TIER1_TREE))
    check(C.unknown_non_baseline_keys(off, known, overnight.REPO) == {}, "OFF: no setting unknown to the pre-Tier-1 tree is on")
    leak = C.unknown_non_baseline_keys({**off, "zz_new_switch": True, "zz_new_choice": "new"}, known, overnight.REPO)
    check(leak == {"zz_new_switch": True, "zz_new_choice": "new"},
          f"OFF: a new switch the rules do not know, on in the bench config, is caught {leak}")
    ref = C.reference_off_settings(so, overnight.REPO)
    cmp = C.compare_gates(overnight.REPO, off, ref)
    check(cmp.get("same") is True, f"OFF gates equal the flag-off reference in the repo tree {cmp.get('differences') or cmp.get('error') or ''}")
    cmpon = C.compare_gates(overnight.REPO, on, ref)
    check(cmpon.get("same") is False, f"ON gates differ from flag off ({len(cmpon.get('differences') or {})} gates)")
    with tempfile.TemporaryDirectory() as td:
        sj = Path(td) / "s.json"
        sj.write_text(json.dumps({**C.settings_defaults(overnight.REPO), **off}))
        r = subprocess.run(["node", str(HERE / "tools" / "dump_docs.mjs"), str(overnight.REPO), str(Path(td) / "d.json"), str(sj)],
                           cwd=td, capture_output=True, text=True, timeout=300)
        same = r.returncode == 0 and (Path(td) / "d.json").read_bytes() == (HERE / "tools" / "docs_base.json").read_bytes()
    check(same, "OFF arm settings: command/skill docs identical to the pre-Tier-1 docs (tools/docs_base.json)")


def test_conditions() -> None:
    print("6. run_meta condition record")
    import conditions as C
    cfg = json.loads((BENCH / "bench.config.json").read_text())
    kit = overnight.Kit(_ns())
    ids = {}
    for model in ("qwen36", "andy42"):
        profs = [str(BENCH / "profiles" / model / f"agent_0{i}.json") for i in (1, 2)]
        check(C.profile_problems(cfg, model, overnight.REPO, profs) == [], f"{model}: bench profiles match gen_profiles.py output")
        for arm in ("on", "off"):
            rec = C.collect_conditions(cfg, model, overnight.REPO, kit.arm_overrides(arm), profs, label=f"selftest {arm}",
                                       bench_root=BENCH, tick_rate=20)
            need = ["condition_id", "code_id", "conditions", "effective_settings", "code", "profiles_sha256",
                    "embedding_cache_at_start", "lmstudio_load", "machine_at_start"]
            missing = [k for k in need if k not in rec]
            eff = rec["effective_settings"]
            ok = (not missing and eff.get("gates") and eff.get("sub_settings", {}).get("extended_commands") is (arm == "on")
                  and len(rec["conditions"]["profiles"]) == 1 and rec["code"]["worktree"].get("sha256_16")
                  and rec["conditions"]["model"]["load_flags"].get("parallel") == "10")
            check(bool(ok), f"{model} {arm}: record complete (condition_id {rec['condition_id']}, code_id {rec['code_id']})"
                  + (f" missing {missing}" if missing else ""))
            ids[(model, arm)] = rec["condition_id"]
        again = C.collect_conditions(cfg, model, overnight.REPO, kit.arm_overrides("on"), profs, bench_root=BENCH, tick_rate=20)
        check(again["condition_id"] == ids[(model, "on")], f"{model}: same settings give the same condition_id")
    check(len(set(ids.values())) == 4, f"4 different condition_ids for 2 models x 2 arms {ids}")
    # the recorded sub-settings (rules in conditions.py) must agree with the code's own gate functions
    so = cfg["mindcraft"]["settings_overrides"]
    pairs = {"craft_fix": "craftFixEnabled", "movement_fixes": "movementFixesEnabled", "flow_fixes": "flowFixesEnabled",
             "unstuck_progress": "unstuckProgressEnabled", "upstream_fixes": "upstreamFixesEnabled",
             "fast_torch_check": "fastTorchCheckEnabled", "background_summaries": "backgroundSummariesOn",
             "embedding_cache": "embeddingCacheOn", "scripted_chat_off": "scriptedChatOff",
             "scripted_lines_to_log": "scriptedLinesToLog", "chat_routing": "chatRouting",
             "run_player_chat_commands": "runPlayerChatCommands", "neutral_persona": "neutralPersonaOn",
             "balanced_examples": "balancedExamplesOn"}
    off = kit.arm_overrides("off")
    cases = {"on": kit.arm_overrides("on"), "off": off, "flag off": {**so, "extended_commands": False},
             "old setup + every boolean switch true": {**off, **{k: True for k in pairs if isinstance(off.get(k), bool)}},
             "new setup + every boolean switch false": {**so, **{k: False for k in pairs if isinstance(off.get(k), bool)}}}
    bad = []
    for name, s in cases.items():
        e = C.effective_settings(overnight.REPO, s)
        sub, g = e.get("sub_settings") or {}, e.get("gates") or {}
        bad += [f"{name}: {k}={sub.get(k)!r} vs {gk}()={g.get(gk)!r}" for k, gk in pairs.items()
                if gk in g and sub.get(k) != g.get(gk)]
        if "startOffModes" in g:
            want = [m for m, k in (("item_collecting", "item_collecting_off"), ("elbow_room", "elbow_room_off")) if sub.get(k)]
            if sorted(g["startOffModes"]) != sorted(want):
                bad.append(f"{name}: startOffModes {g['startOffModes']} vs {want}")
    check(not bad, f"recorded sub-settings equal the code's gates in {len(cases)} setting sets {bad[:4]}")
    kf = overnight.Kit(_ns(off_fixes=True))
    profs = [str(BENCH / "profiles" / "qwen36" / "agent_01.json")]
    fx = C.collect_conditions(cfg, "qwen36", overnight.REPO, kf.arm_overrides("off_fixes"), profs, bench_root=BENCH, tick_rate=20)
    check(fx["condition_id"] not in (ids[("qwen36", "off")], ids[("qwen36", "on")]),
          f"qwen36 off_fixes: its own condition_id {fx['condition_id']}")


def test_api() -> None:
    """7. Anthropic API model (haiku55): plan, profiles, configs, cost, error rules, key handling, bench wrapper."""
    print("7. Anthropic API model (haiku55)")
    import os
    import socket
    import api_kit as K
    import bench_wrappers as W
    sys.path.insert(0, str(BENCH / "common"))
    import conditions as C
    api = K.load_api_models()
    spec = api["models"]["haiku55"]
    check(spec["identifier"] == "claude-haiku-5-5" and spec["api"] == "anthropic" and spec["prompt_order"] == "static_first"
          and spec["params"] == {"output_config": {"effort": "medium"}}, f"api_models.json haiku55 entry {spec}")
    cfg = json.loads((BENCH / "bench.config.json").read_text())
    check("haiku55" not in cfg["models"], "bench.config.json unchanged (no API model; gen_profiles.py stays LM Studio only)")

    # plan
    names = [s.name for s in overnight.Kit(_ns(plan="api", models="haiku55")).build_plan()]
    check(names == ["smoke-haiku55-K1-on", "B-haiku55-K10-on", "B-haiku55-K10-off", "B-haiku55-K3-off", "B-haiku55-K3-on",
                    "analysis"], f"API plan: smoke first, then K10/K3 ABBA, analysis {names}")
    full = [s.name for s in overnight.Kit(_ns(plan="full", models="haiku55", variants="summary_cap_off")).build_plan()]
    check(not any(n.startswith(("L-", "S-")) for n in full) and full[0] == "smoke-haiku55-K1-on",
          f"full plan with haiku55: no latency scripts or LM Studio sim variants {full}")
    mixed = [s.name for s in overnight.Kit(_ns(plan="core", models="qwen36,haiku55", ks="10")).build_plan()]
    check(mixed == ["smoke-haiku55-K1-on", "B-qwen36-K10-on", "B-qwen36-K10-off", "B-haiku55-K10-off", "B-haiku55-K10-on",
                    "analysis"], f"mixed plan {mixed}")
    kit = overnight.Kit(_ns(plan="api", models="haiku55"))
    est = kit.est_stage_b("haiku55")
    check(est < kit.est_stage_b() and abs(kit.est_stage_b("haiku55", smoke=True) - (60 + 20 + 60 + 180 + 90)) < 1,
          f"API estimates: trial {est:.0f} s (no LLM load), smoke {kit.est_stage_b('haiku55', smoke=True):.0f} s")

    with tempfile.TemporaryDirectory() as td:
        # profiles: qwen36 with the model block replaced (real: no url; mock: the fake server)
        real = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "real"), mc_port=25999,
                                 mindserver_port=8999))
        d = real.api_profiles_dir("haiku55", "claude-haiku-5-5") / "haiku55"
        src = BENCH / "profiles" / "qwen36"
        agents = sorted(p.name for p in d.glob("agent_*.json"))
        same = agents == sorted(p.name for p in src.glob("agent_*.json"))
        bad = []
        for n in agents:
            a, b = json.loads((d / n).read_text()), json.loads((src / n).read_text())
            if a["model"] != {"api": "anthropic", "model": "claude-haiku-5-5", "params": {"output_config": {"effort": "medium"}}}:
                bad.append(f"{n} model {a['model']}")
            if {k: v for k, v in a.items() if k != "model"} != {k: v for k, v in b.items() if k != "model"}:
                bad.append(f"{n} differs from qwen36 outside the model block")
            if list(a) != list(b):
                bad.append(f"{n} key order")
        check(same and not bad and len(agents) == 10, f"real API profiles: 10 qwen36 copies, model block replaced, no url {bad[:3]}")
        cfg_api = json.loads(json.dumps(cfg))
        cfg_api["models"]["haiku55"] = {**spec, "identifier": "claude-haiku-5-5"}
        probs = C.profile_problems(cfg_api, "haiku55", overnight.REPO, [str(d / n) for n in agents[:2]])
        check(probs == [], f"the bench runner's profile check accepts them (static_first conversing, modes) {probs}")
        mk = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "mock"), mock="http://127.0.0.1:18999/v1",
                               mock_anthropic="http://127.0.0.1:18998"))
        dm = mk.api_profiles_dir("haiku55", "claude-haiku-5-5") / "haiku55"
        pm = json.loads((dm / "agent_03.json").read_text())
        check("url" not in pm["model"] and pm["embedding"]["url"] == "http://127.0.0.1:18999/v1",
              f"mock API profiles: no model url (every request goes through the relay, whose upstream is the fake "
              f"server); the embedding url is the mock LM Studio {pm['model']} {pm['embedding']}")
        for bad_url in ("https://api.anthropic.com", "http://10.0.0.5:8080"):
            r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "api", "--mock",
                                "http://127.0.0.1:18999/v1", "--mock-anthropic", bad_url], capture_output=True, text=True)
            check(r.returncode != 0 and "never api.anthropic.com" in (r.stdout + r.stderr), f"mock refuses --mock-anthropic {bad_url}")
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "api", "--mock-anthropic",
                            "http://127.0.0.1:18998"], capture_output=True, text=True)
        check(r.returncode != 0 and "--mock validation only" in (r.stdout + r.stderr), "--mock-anthropic without --mock is refused")

        # config the kit writes for an API step
        real.api_key, real.api_key_source = "sk-ant-FAKE-selftest-0123456789abcdef", "test"
        real.emb_state = {"server": real.base_url, "model": cfg["lmstudio"]["embedding_model"], "available": True}
        real.last_load = {"method": "api", "llm": "N/A", "embedding_argv": ["load", cfg["lmstudio"]["embedding_model"], "-y"]}
        cp = real.write_cfg("B-haiku55-K3-on", "haiku55", "on", None, "claude-haiku-5-5")
        c = json.loads(cp.read_text())
        check(c["models"]["haiku55"]["api"] == "anthropic" and c["lmstudio"]["enforce_context_limit"] is False
              and c["lmstudio"]["concurrency_setting_as_recorded"].startswith("N/A") and c["_kit"]["api"]["base_url"] is None
              and c["_kit"]["load"]["method"] == "api" and real.api_key not in cp.read_text()
              and c["mindcraft"]["settings_overrides"]["extended_commands"] is True,
              "API step config: kit-side model entry, no context cap, N/A LM Studio records, no base URL, no key")
        lp = real.write_cfg("B-qwen36-K3-on", "qwen36", "on", None, "bench-qwen36")
        lc = json.loads(lp.read_text())
        check("haiku55" not in lc["models"] and lc["lmstudio"] == {**cfg["lmstudio"], "base_url": lc["lmstudio"]["base_url"]}
              and "api" not in lc["_kit"], "local step config: no API entry, LM Studio section unchanged")

        # cost: prices, cache multipliers, long prompts, prior
        price = K.pricing_for("claude-haiku-5-5", api)
        rec = {"ok": True, "input_tokens": 1000, "cache_read_input_tokens": 3000, "cache_creation_input_tokens": 2000,
               "completion_tokens": 500}
        want = (1000 * 0.10 + 3000 * 0.01 + 2000 * 0.125 + 500 * 0.50) / 1e6
        got = K.call_cost_usd(rec, price)
        got1h = K.call_cost_usd(rec, price, "1h")
        longp = K.call_cost_usd({**rec, "input_tokens": 100_000}, price)
        check(abs(got - want) < 1e-12 and abs(got1h - (want + 2000 * 0.10 * 0.75 / 1e6)) < 1e-12
              and abs(longp - (100_000 * 0.5 + 3000 * 0.05 + 2000 * 0.625 + 500 * 2.5) / 1e6) < 1e-12,
              f"call cost ${got:.6f} (5m writes), ${got1h:.6f} (1h writes), long prompt ${longp:.6f}")
        check(K.call_cost_usd({"ok": False, "status": 429}, price) == 0.0 and K.call_cost_usd({"ok": False, "aborted": True}, price) is None,
              "failed calls cost 0, aborted calls have no usage")
        pr = K.prior_usd_per_agent_hour(api, "claude-haiku-5-5")
        check(0.1 < pr < 0.5, f"prior ${pr:.3f} per agent-hour (cost_prior = the 2026-11-26 measurement, $0.188)")
        calls = [
            {"event": "llm_call", "t_wall": 10, "ok": True, "model": "claude-haiku-5-5", "attempts": 2, "http_errors": [429],
             "latency_s": 2.0, **{k: v for k, v in rec.items() if k != "ok"}, "finish_reason": "end_turn"},
            {"event": "llm_call", "t_wall": 11, "ok": True, "model": "claude-haiku-5-5", "attempts": 1, "http_errors": [],
             "latency_s": 1.0, **{k: v for k, v in rec.items() if k != "ok"}, "finish_reason": "refusal", "refusal_category": "cyber"},
            {"event": "llm_call", "t_wall": 12, "ok": False, "model": "claude-haiku-5-5", "attempts": 6,
             "http_errors": [529, 529, 500, 529, 529, 529], "status": 529, "latency_s": 30.0},
            {"event": "llm_call", "t_wall": 13, "ok": False, "aborted": True, "model": "claude-haiku-5-5", "attempts": 1,
             "http_errors": [], "latency_s": 0.5},
        ]
        s = K.summarize_calls(calls, api)
        check(abs(s["usd"] - 2 * want) < 1e-12 and abs(s["usd_total"] - 3 * want) < 1e-12 and s["refusals"] == 1
              and s["http_429"] == 1 and s["http_529"] == 5 and s["http_5xx"] == 1 and s["retries"] == 6 and s["failed"] == 1
              and s["aborted"] == 1 and s["cache_read_share"] == 0.5 and s["p50_latency_s"] == 1.5,
              f"summarize_calls: cost, refusals, 429/529/5xx, retries, cache-read share, latency {s}")
        # the analysis table reads the same numbers from a run folder
        rd = Path(td) / "night" / "stageB" / "haiku55_K3_on"
        (rd / "mindcraft").mkdir(parents=True)
        (rd / "mindcraft" / "agent_01.jsonl").write_text("".join(json.dumps(e) + "\n" for e in calls) + '{"event": "llm_call", "t_wa')
        (rd / "run_meta.json").write_text(json.dumps({"plan": {"model": "haiku55", "k": 3}, "t_measure_start": 0,
                                                     "t_measure_end": 3600, "t_mindcraft_start": 0, "t_end": 3700,
                                                     "config_snapshot": {"_kit": {"api": {"model": "claude-haiku-5-5"}},
                                                                         "models": {"haiku55": spec}}}))
        am = analyze.api_metrics(rd)
        check(am and abs(am["api_usd_run"] - round(3 * want, 4)) < 1e-9 and abs(am["api_usd_per_agent_h"] - round(3 * want / 3, 3)) < 1e-9
              and am["api_refusals"] == 1 and am["api_http_529"] == 5 and am["api_cache_read_share"] == 0.5,
              f"analyze.api_metrics on a run folder (a torn last line is skipped) {am}")
        check(analyze.api_metrics(BENCH / "results" / "raw" / "stageB" / sorted(p.name for p in (BENCH / "results" / "raw" / "stageB").iterdir() if p.is_dir())[0]) is None,
              "a local-model run has no API metrics")

        # errors that stop the API steps
        e = lambda st, ok=False: {"ok": ok, "status": st, "http_errors": [st] if st else [], "error_type": "x", "error": "m"}
        check(K.fatal_api_error([e(400)], smoke=True) and not K.fatal_api_error([e(400)], smoke=False)
              and K.fatal_api_error([e(401)], smoke=False) and K.fatal_api_error([e(404)], smoke=False)
              and not K.fatal_api_error([e(429), e(529)], smoke=True)
              and K.fatal_api_error([e(None, True)] + [e(400)] * 10, smoke=False)
              and not K.fatal_api_error([e(400)] * 10 + [e(None, True)], smoke=False)
              and K.fatal_api_error([e(402)], smoke=False)
              and K.fatal_api_error([{**e(429), "error": '429 {"error":{"details":{"error_code":"enforced_spend_limit_reached"}}}'}], smoke=False)
              and not K.fatal_api_error([e(429)] * 30, smoke=False),
              "fatal API errors: smoke stops on 400-404/413, trials on 401/402/403/404, a spend cap, or 10 400s in a row; "
              "plain 429s never")

        # cost guard before a step: spent + projected remaining > cap -> stop the API steps
        g = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "night"), max_usd=1.0))
        g.log = lambda msg="": None
        steps = g.build_plan()
        ledger = g.api_ledger()
        check(len(ledger) == 1 and abs(ledger[0]["usd"] - 3 * want) < 1e-12 and ledger[0]["agent_s"] == 3 * 3700,
              f"ledger reads the night's API runs {ledger}")
        rate, src = g.api_rate("haiku55", "on", ledger)
        check(src.startswith("measured") and abs(rate - 3 * want / 11100) < 1e-15, f"measured rate {rate * 3600:.6f}/agent-h ({src})")
        g.a.cost_prior_usd_per_agent_hour = None
        g.plan = steps
        why = g.api_guard_before(steps[1], steps[2:])
        check(why is None and g.pair_state[("haiku55", 10, None)][0] == "started",
              f"guard lets the K10 pair start under a $1 cap at the measured rate ({why})")
        g.pair_state.clear()
        g.max_usd = 0.002  # fits the smoke trial alone, not a pair
        smoke_ok = g.api_guard_before(steps[0], steps[1:])
        trials = g.api_guard_before(steps[1], steps[2:])
        check(smoke_ok is None and trials and "pair skipped" in trials and "B-haiku55-K10-on + B-haiku55-K10-off" in trials,
              f"the smoke trial is checked against its own cost only; a trial against its whole pair ({trials})")
        check(g.can_run(steps[2], steps[3:]) == trials and g.api_halt is None and g.can_run(Step_local(), []) is None,
              "the pair's other trial is skipped with it; no global stop; local steps are not affected")

        # the key: read order, mock rule, scan
        repo = Path(td) / "repo"
        repo.mkdir()
        (repo / "keys.json").write_text(json.dumps({"ANTHROPIC_API_KEY": " sk-ant-from-file \n"}))
        old = os.environ.get("ANTHROPIC_API_KEY")
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-from-env"
        try:
            k1 = K.read_api_key(repo, mock=False)
            (repo / "keys.json").write_text(json.dumps({"ANTHROPIC_API_KEY": ""}))
            k2 = K.read_api_key(repo, mock=False)
            k3 = K.read_api_key(repo, mock=True)
            os.environ["ANTHROPIC_API_KEY"] = "sk-ant-FAKE-x"
            k4 = K.read_api_key(repo, mock=True)
            del os.environ["ANTHROPIC_API_KEY"]
            k5 = K.read_api_key(repo, mock=False)
        finally:
            if old is None:
                os.environ.pop("ANTHROPIC_API_KEY", None)
            else:
                os.environ["ANTHROPIC_API_KEY"] = old
        check(k1[0] == "sk-ant-from-file" and k2[0] == "sk-ant-from-env" and k3[0] is None and k4[0] == "sk-ant-FAKE-x"
              and k5[0] is None and "empty" in k5[1],
              "key: keys.json first, then the environment; mock takes only a FAKE key from the environment; none -> reason")
        # BENCH/.env (the folder holding REPO), used only when keys.json and the environment have no key
        dot = repo.parent / ".env"
        saved_env = os.environ.pop("ANTHROPIC_API_KEY", None)
        try:
            dot.write_text("# comment\nOTHER=1\nexport ANTHROPIC_API_KEY=\"sk-ant-api03-Dot_env-1\"\n")
            d1 = K.read_api_key(repo, mock=False)
            dot.write_text("ANTHROPIC_API_KEY=sk-ant-api03-Dot_env-2  # trailing comment\n")
            d2 = K.read_api_key(repo, mock=False)
            d3 = K.read_api_key(repo, mock=True)  # mock never reads .env
            dot.write_text("ANTHROPIC_API_KEY='sk-ant-ab cd'\n")
            d4 = K.read_api_key(repo, mock=False)
            os.environ["ANTHROPIC_API_KEY"] = "sk-ant-from-env"
            d5 = K.read_api_key(repo, mock=False)  # the environment wins over .env
            os.environ.pop("ANTHROPIC_API_KEY", None)
            # the .env one folder further up is read when BENCH/.env has no key, and BENCH/.env wins over it
            nested = Path(td) / "outer" / "bench" / "repo"
            nested.mkdir(parents=True)
            (nested / "keys.json").write_text(json.dumps({"ANTHROPIC_API_KEY": ""}))
            (Path(td) / "outer" / ".env").write_text("ANTHROPIC_API_KEY=sk-ant-api03-Outer_1\n")
            d6 = K.read_api_key(nested, mock=False)
            (nested.parent / ".env").write_text("ANTHROPIC_API_KEY=sk-ant-api03-Bench_1\n")
            d7 = K.read_api_key(nested, mock=False)
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)
            if saved_env is not None:
                os.environ["ANTHROPIC_API_KEY"] = saved_env
            dot.write_text("")
        check(d1[0] == "sk-ant-api03-Dot_env-1" and d1[1].endswith("/.env") and d2[0] == "sk-ant-api03-Dot_env-2"
              and d3[0] is None and d4[0] is None and "sk-ant-ab cd" not in d4[1] and d5[0] == "sk-ant-from-env"
              and d6 == ("sk-ant-api03-Outer_1", "outer/.env") and d7 == ("sk-ant-api03-Bench_1", "bench/.env"),
              ".env: read after keys.json and the environment (export, quotes, comments), BENCH/.env before the one "
              "above it; format-checked; never in mock")
        bad = []
        for k in ("sk-ant-api03-ab\x07cd", "sk-ant-ab cd", 'sk-ant-"ab"', "sk-ab", "sk-ant-ab\ncd", "sk-ant-abé"):
            (repo / "keys.json").write_text(json.dumps({"ANTHROPIC_API_KEY": k}))
            got = K.read_api_key(repo, mock=False)
            if got[0] is not None or k in got[1] or k.strip() in got[1]:
                bad.append(repr(k))
        (repo / "keys.json").write_text(json.dumps({"ANTHROPIC_API_KEY": "sk-ant-api03-Ab_9-xyz"}))
        check(not bad and K.read_api_key(repo, mock=False)[0] == "sk-ant-api03-Ab_9-xyz",
              f"key format: a control character, space, quote, line break, non-ASCII or other prefix is refused, and the "
              f"message does not contain the key {bad}")
        esc = Path(td) / "scan_esc"
        esc.mkdir()
        weird = "sk-ant-FAKE-a\x07b-" + "7" * 20
        (esc / "rec.jsonl").write_text(json.dumps({"error": f"bad header {weird}"}) + "\n")
        check(K.scan_for_secret(esc, weird) == ["rec.jsonl"], "the key scan also finds the JSON-escaped form of a key")
        sroot = Path(td) / "scan"
        (sroot / "a" / "b").mkdir(parents=True)
        secret = "sk-ant-FAKE-scan-" + "9" * 24
        (sroot / "a" / "b" / "log.txt").write_bytes(b"x" * 100 + secret.encode() + b"y")
        (sroot / "clean.txt").write_text("nothing here")
        (sroot / "link").symlink_to(sroot / "a" / "b" / "log.txt")
        hits = K.scan_for_secret(sroot, secret)
        border = Path(td) / "scan2"
        border.mkdir()
        (border / "f").write_bytes(b"z" * 15 + secret.encode())
        check(hits == [str(Path("a") / "b" / "log.txt")] and K.scan_for_secret(border, secret, chunk=16) == ["f"]
              and K.scan_for_secret(sroot / "a" / "b", "sk-ant-FAKE-other-key-00000") == [],
              f"key scan finds the key (also across a chunk border), skips symlinks {hits}")

        # bench_wrappers: the key reaches only `node main.js`, and no other ANTHROPIC_* variable does
        probe = Path(td) / "probe"
        probe.mkdir()
        js = ("console.log(JSON.stringify({key: process.env.ANTHROPIC_API_KEY || null, base: process.env.ANTHROPIC_BASE_URL || null,"
              " other: Object.keys(process.env).filter(k => k.startsWith('ANTHROPIC_') || k.startsWith('NODE_OPTIONS')"
              " || k.startsWith('NODE_DEBUG')).sort()}))")
        (probe / "main.js").write_text(js)
        (probe / "other.js").write_text(js)
        shim = W.subprocess_with_child_env({"ANTHROPIC_API_KEY": "sk-ant-FAKE-k", "ANTHROPIC_BASE_URL": "http://127.0.0.1:1"})
        env = {**os.environ, "ANTHROPIC_AUTH_TOKEN": "t", "ANTHROPIC_LOG": "debug", "NODE_DEBUG": "http"}
        p1 = shim.Popen(["node", "main.js"], cwd=probe, env=env, stdout=subprocess.PIPE, text=True)
        o1 = json.loads(p1.communicate()[0])
        p2 = shim.Popen(["node", "other.js"], cwd=probe, env={k: v for k, v in env.items()
                                                              if not k.startswith("ANTHROPIC_") and k != "NODE_DEBUG"},
                        stdout=subprocess.PIPE, text=True)
        o2 = json.loads(p2.communicate()[0])
        check(o1 == {"key": "sk-ant-FAKE-k", "base": "http://127.0.0.1:1", "other": ["ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"]}
              and o2 == {"key": None, "base": None, "other": []},
              f"Mindcraft child env: only the handed key (+ mock base URL), no NODE_DEBUG; other children get none {o1} {o2}")
        import io
        os.environ["ANTHROPIC_PROFILE"] = "x"
        os.environ["NODE_OPTIONS"] = "--report-on-fatalerror"
        took = W.take_api_key(io.StringIO("sk-ant-FAKE-k\n"))
        check(took == "sk-ant-FAKE-k" and not [k for k in os.environ if k.startswith("ANTHROPIC_")]
              and "NODE_OPTIONS" not in os.environ,
              "bench_wrappers reads the key from stdin and drops ANTHROPIC_*, NODE_OPTIONS and NODE_DEBUG from its environment")

        # run_stage_b's preflight through bench_wrappers (dry run; LM Studio URL = a closed local port, nothing started)
        with socket.socket() as so:
            so.bind(("127.0.0.1", 0))
            dead = so.getsockname()[1]
        c2 = json.loads(cp.read_text())
        c2["lmstudio"]["base_url"] = f"http://127.0.0.1:{dead}/v1"
        c2["mindcraft"]["dir"] = str(overnight.REPO)
        (Path(td) / "c2.json").write_text(json.dumps(c2))
        r = subprocess.run([sys.executable, str(HERE / "bench_wrappers.py"), "stage_b", "--cfg", str(Path(td) / "c2.json"),
                            "--out-root", str(Path(td) / "wout"), "--server-dir", str(Path(td) / "srv"), "--profiles-dir",
                            str(d.parent), "--lms-bin", "/usr/bin/false", "--key-stdin", "--", "--model", "haiku55", "--k", "2",
                            "--dry-run"],
                           capture_output=True, text=True, timeout=300, input="sk-ant-FAKE-k\n",
                           env={k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")})
        out = r.stdout + r.stderr
        probs = out.split("PREFLIGHT PROBLEMS:")[1].split("(dry run")[0] if "PREFLIGHT PROBLEMS:" in out else ""
        check(r.returncode == 0 and "dry run: nothing started" in out and "does not list" not in probs
              and "another bench model" not in probs and "profile missing" not in probs
              and "conversing prompt differs" not in probs and "modes differ" not in probs
              and not (Path(td) / "wout").exists(),
              "run_stage_b preflight (dry run): the LM Studio identifier check is bypassed for the API model; profiles accepted"
              + ("" if r.returncode == 0 else f" rc {r.returncode}: {out[-400:]}"))


def test_review_fixes() -> None:
    """8. Fixes from the review of the API plan (M1, M2a, M2c, minor 1-7; M2b is tested in mindcraft-ce)."""
    print("8. review fixes")
    import signal
    import time as _t
    import api_kit as K
    api = K.load_api_models()
    spec = api["models"]["haiku55"]
    with tempfile.TemporaryDirectory() as td:
        # M1: per-pair guard, resume and deadline exclusion, unpaired trial message
        g = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "n1"), max_usd=15.0))
        g.log = lambda msg="": None
        steps = g.build_plan()
        g.plan = steps
        why, need, what = g._guard_decide(steps[1], steps[2:], 0.0, [], {}, _t.time(), {})
        check(why is None and "B-haiku55-K10-on, B-haiku55-K10-off" in what and abs(need - 2 * g.project_usd(steps[1], [])) < 1e-9,
              f"a pair is projected whole ({what})")
        g.a.resume = "x"
        g.state["steps"] = {"B-haiku55-K10-on": {"status": "done"}}
        why, need, what = g._guard_decide(steps[2], steps[3:], 0.0, [], {}, _t.time(), {})
        check(what.startswith("pair B-haiku55-K10-off ") and abs(need - g.project_usd(steps[2], [])) < 1e-9,
              f"--resume: a trial done in an earlier session is not projected again ({what})")
        g.a.resume, g.state["steps"] = None, {}
        g.deadline = _t.time() + steps[1].est_s + 10
        why, need, what = g._guard_decide(steps[1], steps[2:], 0.0, [], {}, _t.time(), {})
        check(what.startswith("pair B-haiku55-K10-on ") and "K10-off" not in what,
              f"--deadline: a trial the deadline will skip is not projected ({what})")
        g.deadline = 0
        ps = {("haiku55", 10, None): ("started", None)}
        why, _, _ = g._guard_decide(steps[2], steps[3:], 14.0, [], ps, _t.time(), {})
        check(why and "UNPAIRED" in why, f"a started pair's trial that no longer fits is skipped and named unpaired ({why})")
        sims = {}
        for sc in ("1.7x", "1.8x"):
            r = subprocess.run([sys.executable, str(HERE / "mock" / "sim_pairs.py"), sc, str(Path(td) / f"sim{sc}")],
                               capture_output=True, text=True, timeout=300)
            sims[sc] = r.stdout
            check(r.returncode == 0 and f"== {sc}: ALL OK" in r.stdout,
                  f"simulated night {sc} (real Kit loop, exact costs): " + " / ".join(
                      ln.strip()[5:] for ln in r.stdout.splitlines() if ln.strip().startswith("ok") or "FAIL" in ln)[:400])
        check("SIGHUP handled like SIGTERM" in sims["1.7x"] and "ok   SIGHUP" in sims["1.7x"], "SIGHUP gets the same clean wrap-up")
        # at the measured prior (about $0.18 per agent-hour): smoke + K10 pair ~$2.13, + K3 pair ~$2.77
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "api", "--models", "haiku55",
                            "--max-usd", "2.5"], capture_output=True, text=True)
        k3 = [ln for ln in r.stdout.splitlines() if ln.strip().startswith("B-haiku55-K3")]
        k10 = [ln for ln in r.stdout.splitlines() if ln.strip().startswith("B-haiku55-K10")]
        check(all("skip" in ln for ln in k3) and not any("skip" in ln for ln in k10) and
              bool(k3) and bool(k10), "dry run with --max-usd 2.5: the K10 pair runs, the K3 pair is marked as skipped by the guard")

        # M2a: rate limits from the smoke trial's headers
        rl = {"requests-limit": 60, "requests-remaining": 50, "input-tokens-limit": 2000000, "output-tokens-limit": 400000,
              "tokens-limit": 2400000, "requests-reset": "x"}
        calls = [{"event": "llm_call", "t_wall": 100 + i * 3, "ok": True, "attempts": 1, "input_tokens": 1000,
                  "cache_creation_input_tokens": 200, "cache_read_input_tokens": 3000, "completion_tokens": 300,
                  "ratelimit": rl} for i in range(20)]  # 20 calls in 60 s from 1 agent
        lim = K.latest_rate_limits(calls)
        dem = K.per_agent_demand(calls, 1, 100, 160)
        p10, p3, p2 = (K.rate_projection(lim, dem, k) for k in (10, 3, 2))
        check(lim == {"requests": 60, "input_tokens": 2000000, "output_tokens": 400000, "tokens": 2400000}
              and abs(dem["requests"] - 20) < 1e-9 and abs(dem["input_tokens"] - 24000) < 1e-9 and abs(dem["output_tokens"] - 6000) < 1e-9,
              f"rate limits read from the headers, per-agent demand (cache reads do not count toward ITPM) {lim} {dem}")
        check(p10["decision"] == "skip" and p3["decision"] == "warn" and p2["decision"] == "ok"
              and p10["limits"]["requests"]["share"] == 3.333,
              f"projection: K10 333% -> skip, K3 100% -> warn, K2 67% -> ok ({p10['worst_share']}, {p3['worst_share']}, {p2['worst_share']})")
        rk = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "n2")))
        rk.log = lambda msg="": None
        rk.plan = rk.build_plan()
        sd = Path(td) / "n2" / "smoke" / "stageB" / "haiku55_K1_smoke"
        (sd / "mindcraft").mkdir(parents=True)
        (sd / "mindcraft" / "agent_01.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
        (sd / "run_meta.json").write_text(json.dumps({"plan": {"model": "haiku55", "k": 1}, "t_mindcraft_start": 90,
                                                      "t_measure_start": 100, "t_measure_end": 160, "t_end": 170}))
        why = rk.api_guard_before(rk.plan[1], rk.plan[2:])
        why3 = rk.api_guard_before(rk.plan[3], rk.plan[4:])
        check(why and why.startswith("rate limits: at K=10") and why3 is None
              and any("!!! RATE LIMITS (haiku55 K=10)" in w for w in rk.warnings)
              and any("!!! RATE LIMITS (haiku55 K=3)" in w for w in rk.warnings)
              and rk.state["api"]["rate_limits"]["haiku55"]["projections"][0]["decision"] == "skip",
              f"after the smoke trial: K10 pair skipped for rate limits, K3 pair runs with a loud warning ({why})")

        # M2c: throttled trials
        s_ok = {"attempts": 100, "calls": 95, "http_429": 3, "retries": 5}
        s_429 = {"attempts": 100, "calls": 80, "http_429": 12, "retries": 20}
        s_ret = {"attempts": 130, "calls": 100, "http_429": 2, "retries": 30}
        check(K.throttle_numbers(s_ok)[2] is False and K.throttle_numbers(s_429)[2] is True
              and K.throttle_numbers(s_ret)[2] is True and K.throttle_numbers(s_429)[0] == 0.12,
              "throttled = 429 share of attempts > 5% or retries per call > 0.25")
        night = Path(td) / "n3" / "stageB" / "haiku55_K10_on"
        (night / "mindcraft").mkdir(parents=True)
        recs = [{"event": "llm_call", "t_wall": 10 + i, "ok": True, "model": "claude-haiku-5-5", "attempts": 2 if i % 3 == 0 else 1,
                 "http_errors": [429] if i % 3 == 0 else [], "latency_s": 2, "input_tokens": 10, "completion_tokens": 10,
                 "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0} for i in range(30)]
        (night / "mindcraft" / "agent_01.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
        (night / "run_meta.json").write_text(json.dumps({"plan": {"model": "haiku55", "k": 10}, "t_measure_start": 0,
                                                         "t_measure_end": 100, "t_mindcraft_start": 0, "t_end": 110,
                                                         "config_snapshot": {"_kit": {"api": {"model": "claude-haiku-5-5"}}}}))
        am = analyze.api_metrics(night)
        check(am["api_throttled"] is True and am["api_429_share"] == 0.25 and am["api_retries_per_call"] == 0.333,
              f"analyze.api_metrics flags a throttled trial and shows both numbers {am['api_429_share']} {am['api_retries_per_call']}")

        # minor 2: a run without t_end counts agent time only up to its last call
        lk = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "n4")))
        ld = Path(td) / "n4" / "stageB" / "haiku55_K3_on"
        (ld / "mindcraft").mkdir(parents=True)
        (ld / "mindcraft" / "a.jsonl").write_text(json.dumps({**recs[0], "t_wall": 1100.0}) + "\n")
        (ld / "run_meta.json").write_text(json.dumps({"plan": {"model": "haiku55", "k": 3}, "t_mindcraft_start": 1000.0,
                                                      "config_snapshot": {"_kit": {"api": {"model": "claude-haiku-5-5"}}}}))
        led = lk.api_ledger()
        check(len(led) == 1 and led[0]["agent_s"] == 300.0, f"unfinished run: agent-seconds end at its last call ({led})")

        # minor 5: three monitor errors in a row stop the step; unpriced calls fail the smoke trial
        mk = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "n5")))
        mk.log = lambda msg="": None
        t0 = _t.time()

        def broken():
            raise RuntimeError("guard bug")
        rc = mk.run_proc(["sleep", "60"], Path(td) / "n5" / "log.txt", 120, Path(td), monitor=broken)
        check(_t.time() - t0 < 20, f"a monitor that fails 3 times in a row stops the trial ({_t.time() - t0:.0f} s, rc {rc})")
        ud = Path(td) / "n5" / "smoke" / "stageB" / "haiku55_K1_smoke"
        (ud / "mindcraft").mkdir(parents=True)
        (ud / "mindcraft" / "a.jsonl").write_text(json.dumps({**recs[1], "model": "claude-unknown-9"}) + "\n")
        (ud / "run_meta.json").write_text(json.dumps({"plan": {"model": "haiku55", "k": 1}}))
        arc, amsg = mk.api_health(ud, smoke=True)
        check(arc == 1 and "no price in api_models.json" in amsg, f"smoke trial with unpriced calls fails ({amsg})")

        # minor 7: API profiles written from other settings are moved aside and written again
        pk = overnight.Kit(_ns(plan="api", models="haiku55", out=str(Path(td) / "n6")))
        pk.log = lambda msg="": None
        d = pk.api_profiles_dir("haiku55", "claude-haiku-5-5")
        again = pk.api_profiles_dir("haiku55", "claude-haiku-5-5")
        before = sorted(p.name for p in d.iterdir())
        pk.api["models"]["haiku55"]["params"] = {"output_config": {"effort": "high"}}
        pk.api_profiles_dir("haiku55", "claude-haiku-5-5")
        new = json.loads((d / "haiku55" / "agent_01.json").read_text())["model"]["params"]
        old = [p for p in d.iterdir() if p.name.startswith("_old_haiku55_")]
        check(again == d and before == ["haiku55", "haiku55.kit_spec.json"] and new == {"output_config": {"effort": "high"}}
              and len(old) == 1 and json.loads((old[0] / "agent_01.json").read_text())["model"]["params"] == spec["params"]
              and pk.state["api_profiles"]["haiku55"]["model_block"]["params"] == new
              and any("written again" in w for w in pk.warnings),
              "stale API profiles (other params) are moved aside, written again and recorded; unchanged ones are reused")


def test_layout() -> None:
    """9. Cache-friendly prompt layout (claude.js params.prompt_layout 'state_after_history')."""
    print("9. Cache-friendly prompt layout (haiku55_cache, haiku55_high_cache)")
    import api_kit as K
    sys.path.insert(0, str(BENCH / "common"))
    import conditions as C
    api = K.load_api_models()
    partners = {"haiku55_cache": "haiku55", "haiku55_high_cache": "haiku55_high"}
    for key, base in partners.items():
        a, b = api["models"].get(key) or {}, api["models"][base]
        ok = (a.get("identifier") == b["identifier"] and a.get("prompt_order") == b["prompt_order"]
              and a.get("profiles_from") == b["profiles_from"] and a.get("api") == b["api"]
              and a.get("params") == {**b["params"], "prompt_layout": "state_after_history",
                                      **(HIGH_CACHE_REQUEST if key == "haiku55_high_cache" else {})}
              and K.prompt_layout_of(a.get("params")) == "state_after_history" and K.prompt_layout_of(b["params"]) == "default")
        check(ok, f"api_models.json {key} = {base} + params.prompt_layout state_after_history"
              + (f" (+ {HIGH_CACHE_REQUEST})" if key == "haiku55_high_cache" else ""))
    ident = api["models"]["haiku55_cache"]["identifier"]
    p0, p1 = K.prior_usd_per_agent_hour(api, ident), K.prior_usd_per_agent_hour(api, ident, "5m", "haiku55_cache")
    scale = api["models"]["haiku55_cache"]["cost_prior_scale"]
    check(abs(p1 - p0 * scale) < 1e-12 and K.prior_usd_per_agent_hour(api, ident, "5m", "haiku55") == p0,
          f"cost prior: ${p0:.3f} per agent-hour, x {scale} for haiku55_cache = ${p1:.3f}")
    names = [s.name for s in overnight.Kit(_ns(plan="api", models="haiku55,haiku55_cache,haiku55_high_cache,haiku55_high",
                                                arms="on", ks="10")).build_plan()]
    want = ["smoke-haiku55-K1-on", "smoke-haiku55_cache-K1-on", "smoke-haiku55_high_cache-K1-on", "smoke-haiku55_high-K1-on",
            "B-haiku55-K10-on", "B-haiku55_cache-K10-on", "B-haiku55_high_cache-K10-on", "B-haiku55_high-K10-on", "analysis"]
    check(names == want, f"plan: one smoke trial per model, then the trials in --models order {names}")
    r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "api", "--models",
                        "haiku55,haiku55_cache", "--arms", "on", "--ks", "10", "--warmup-min", "5", "--measure-min", "20"],
                       capture_output=True, text=True)
    lines = [ln for ln in r.stdout.splitlines() if "API model haiku55" in ln]
    check(r.returncode == 0 and len(lines) == 2 and "prompt layout default" in lines[0]
          and "prompt layout state_after_history" in lines[1] and "cost_prior_scale" in lines[1]
          and "B-haiku55_cache-K10-on" in r.stdout, f"dry run lists both models with their layout and estimate {lines}")
    cfg = json.loads((BENCH / "bench.config.json").read_text())
    with tempfile.TemporaryDirectory() as td:
        kit = overnight.Kit(_ns(plan="api", models="haiku55,haiku55_cache", out=str(Path(td) / "real")))
        cfg_api = json.loads(json.dumps(cfg))
        ids, recs = {}, {}
        for key in ("haiku55", "haiku55_cache", "haiku55_high", "haiku55_high_cache"):
            d = kit.api_profiles_dir(key, ident) / key
            profs = sorted(d.glob("agent_*.json"))
            blk = json.loads(profs[0].read_text())["model"]
            if key.endswith("_cache"):
                check(blk == {"api": "anthropic", "model": ident, "params": api["models"][key]["params"]} and "url" not in blk,
                      f"{key} profiles: model block with params.prompt_layout, no url {blk}")
            cfg_api["models"][key] = {**api["models"][key], "identifier": ident}
            if key == "haiku55_cache":
                check(C.profile_problems(cfg_api, key, overnight.REPO, [str(x) for x in profs[:2]]) == [],
                      "the bench runner's profile check accepts the haiku55_cache profiles")
            rec = C.collect_conditions(cfg_api, key, overnight.REPO, kit.arm_overrides("on"), [str(x) for x in profs[:2]],
                                       bench_root=BENCH, tick_rate=20)
            ids[key], recs[key] = rec["condition_id"], rec
        cond = recs["haiku55_cache"]["conditions"]
        check(cond["model"]["params"].get("prompt_layout") == "state_after_history"
              and cond["profiles"][0]["model"]["params"].get("prompt_layout") == "state_after_history"
              and "prompt_layout" not in (recs["haiku55"]["conditions"]["model"]["params"] or {}),
              "run_meta conditions show the layout (conditions.model.params and the profiles' model params)")
        check(len(set(ids.values())) == 4, f"4 different condition_ids {ids}")
        # analysis: two fake trials that differ only in the layout -> the Prompt layout table with a Δ row
        rows = []
        for key, (inp, rd_, wr) in {"haiku55": (3000, 4260, 130), "haiku55_cache": (1120, 5430, 860)}.items():
            rd = Path(td) / "night" / "stageB" / f"{key}_K10_on"
            (rd / "mindcraft").mkdir(parents=True)
            recs_ = [{"event": "llm_call", "t_wall": 10 + i, "ok": True, "model": ident, "purpose": "conversation", "attempts": 1,
                      "input_tokens": inp, "cache_read_input_tokens": rd_, "cache_creation_input_tokens": wr,
                      "completion_tokens": 55, "latency_s": 0.7} for i in range(20)]
            (rd / "mindcraft" / "agent_01.jsonl").write_text("".join(json.dumps(e) + "\n" for e in recs_))
            (rd / "run_meta.json").write_text(json.dumps({"plan": {"model": key, "k": 10}, "t_measure_start": 0, "t_measure_end": 3600,
                                                         "t_mindcraft_start": 0, "t_end": 3700,
                                                         "config_snapshot": {"_kit": {"api": {"model": ident}},
                                                                             "models": {key: cfg_api["models"][key]}}}))
            am = analyze.api_metrics(rd)
            rows.append({"model": key, "agents": 10, "arm": "on", "variant": "", "decisions_per_agent_hour": 360.0,
                         "conv_p50_s": 0.6, "parse_failure_rate": 0.02, "command_failure_rate": 0.18,
                         "discarded_reply_rate": 0.02, **am})
        sec = "\n".join(analyze.layout_section(rows))
        dl = [ln for ln in sec.splitlines() if "**Δ state_after_history vs default**" in ln]
        cells = [c.strip() for c in dl[0].split("|")] if dl else []
        c0, c1 = rows[0]["api_conv_usd_per_call"], rows[1]["api_conv_usd_per_call"]
        want_usd = K.call_cost_usd({"ok": True, "input_tokens": 1120, "cache_read_input_tokens": 5430,
                                    "cache_creation_input_tokens": 860, "completion_tokens": 55}, K.pricing_for(ident, api))
        check(rows[0]["api_prompt_layout"] == "default" and rows[1]["api_prompt_layout"] == "state_after_history"
              and abs(c1 - round(want_usd, 6)) < 1e-9 and rows[1]["api_conv_cache_write"] == 860
              and "## Prompt layout" in sec and "state_after_history (haiku55_cache)" in sec and "default (haiku55)" in sec
              and len(cells) > 10 and cells[7] == f"{(c1 / c0 - 1) * 100:+.0f}%" and cells[8] == f"{(1120 / 3000 - 1) * 100:+.0f}%",
              f"analysis: api_metrics reads the layout and per-call tokens; the Prompt layout table pairs the two with a Δ row {cells[6:10]}")
        check(analyze.layout_section(rows[:1]) == [], "no Prompt layout table without a pair")


def test_no_embedding() -> None:
    """10. haiku55_high_cache_noex / _fixedex: no embedding model, no LM Studio, conversation_examples none / fixed."""
    print("10. API models without LM Studio (haiku55_high_cache_noex, haiku55_high_cache_fixedex)")
    import os
    import socket
    import threading
    import api_kit as K
    import bench_wrappers as W
    sys.path.insert(0, str(BENCH / "common"))
    import conditions as C
    api = K.load_api_models()
    base = api["models"]["haiku55_high_cache"]
    modes = {"haiku55_high_cache_noex": "none", "haiku55_high_cache_fixedex": "fixed"}
    # params.thinking may differ (2026-11-27: haiku55_high_cache_noex alone has thinking {type adaptive, display
    # summarized}, so the thinking summary is recorded with every decision); every other key must be equal
    def no_thinking(m: dict) -> dict:
        out = {k: v for k, v in m.items() if k not in ("label", "on_settings", "embedding")}
        out["params"] = {k: v for k, v in (out.get("params") or {}).items() if k != "thinking"}
        return out
    for key, mode in modes.items():
        a = api["models"].get(key) or {}
        same = no_thinking(a) == no_thinking(base)
        th = (a.get("params") or {}).get("thinking")
        check(same and a.get("on_settings") == {**base.get("on_settings", {}), "conversation_examples": mode}
              and "embedding" in a and a["embedding"] is None
              and (th is None or th == {"type": "adaptive", "display": "summarized"}),
              f"api_models.json {key} = haiku55_high_cache + on_settings conversation_examples {mode} + embedding null"
              f" (params.thinking may differ: {th})")
    plan_models = "haiku55_high_cache_noex,haiku55_high_cache_fixedex"
    kit = overnight.Kit(_ns(plan="api", models=plan_models, arms="on", ks="10", warmup_min=5, measure_min=20))
    steps = kit.build_plan()
    check([s.name for s in steps] == ["smoke-haiku55_high_cache_noex-K1-on", "smoke-haiku55_high_cache_fixedex-K1-on",
                                      "B-haiku55_high_cache_noex-K10-on", "B-haiku55_high_cache_fixedex-K10-on", "analysis"],
          f"plan for the real test {[s.name for s in steps]}")
    mixed = overnight.Kit(_ns(plan="api", models=plan_models + ",haiku55_high_cache", arms="on", ks="10"))
    local = overnight.Kit(_ns(plan="core", models="qwen36,haiku55_high_cache_noex", ks="10"))
    check(not kit.api_embedding("haiku55_high_cache_noex") and kit.api_embedding("haiku55_high_cache")
          and not kit.plan_needs_lms(steps) and mixed.plan_needs_lms(mixed.build_plan())
          and local.plan_needs_lms(local.build_plan()),
          "LM Studio is needed only by a local model or an API model with an embedding model")
    check(kit.est_load("haiku55_high_cache_noex") == 0 and kit.est_load("haiku55_high_cache") > 0,
          "no load time for a model without an embedding model")
    on = kit.arm_overrides("on", None, "haiku55_high_cache_noex")
    off = kit.arm_overrides("off", None, "haiku55_high_cache_noex")
    check(on.get("conversation_examples") == "none" and on.get("extended_commands") is True
          and "conversation_examples" not in off and off == kit.arm_overrides("off")
          and "conversation_examples" not in kit.arm_overrides("on")
          and kit.arm_overrides("on", None, "haiku55") == kit.arm_overrides("on")
          and kit.arm_overrides("on", None, "haiku55_high_cache") == {**kit.arm_overrides("on"), "summary_max_in_flight": 0},
          "on_settings reach only that model's ON arm; the OFF arm stays the pure baseline; other models unchanged")
    r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "api", "--models", plan_models,
                        "--arms", "on", "--ks", "10", "--warmup-min", "5", "--measure-min", "20", "--max-usd", "15"],
                       capture_output=True, text=True)
    out = r.stdout
    check(r.returncode == 0 and "LM Studio: not used by this plan" in out and "only the embedding model" not in out
          and not re.search(r"\blms (load|unload|ps|ls)\b", out) and out.count("no embedding block") == 2
          and '"conversation_examples": "none"' in out and '"conversation_examples": "fixed"' in out,
          "dry run of the real-test plan: no lms step, LM Studio not used, both models with their setting")
    with tempfile.TemporaryDirectory() as td:
        real = overnight.Kit(_ns(plan="api", models=plan_models, out=str(Path(td) / "real"), mc_port=25999, mindserver_port=8999))
        real.log = lambda msg="": None
        calls = []
        real.listed_ids = lambda: calls.append("listed_ids")
        real.lms_cmd = lambda *a, **k: (calls.append(("lms",) + a), (0, ""))[1]
        ident = real.prepare_api("haiku55_high_cache_noex")
        check(ident == "claude-haiku-5-5" and not calls and real.api_lms_ok is False
              and real.emb_state.get("configured") is False and real.emb_state.get("available") is False
              and real.last_load.get("embedding_argv") is None,
              f"prepare_api: no lms command, no LM Studio URL, recorded as not configured {calls} {real.emb_state}")
        cfgp = real.write_cfg("B-haiku55_high_cache_noex-K2-on", "haiku55_high_cache_noex", "on", None, ident)
        c = json.loads(cfgp.read_text())
        check(c["mindcraft"]["settings_overrides"].get("conversation_examples") == "none"
              and c["_kit"]["api"]["embedding"]["configured"] is False
              and "LM Studio is not used" in c["lmstudio"]["concurrency_setting_as_recorded"],
              "step config: the setting in settings_overrides, embedding not configured, LM Studio N/A")
        d = real.api_profiles_dir("haiku55_high_cache_noex", ident) / "haiku55_high_cache_noex"
        src = BENCH / "profiles" / "qwen36"
        bad = []
        for p in sorted(d.glob("agent_*.json")):
            a, b = json.loads(p.read_text()), json.loads((src / p.name).read_text())
            want_params = (api["models"]["haiku55_high_cache_noex"].get("params") or {})
            if "embedding" in a or a["model"] != {"api": "anthropic", "model": ident, "params": want_params} \
                    or {k: v for k, v in want_params.items() if k != "thinking"} != \
                    {k: v for k, v in (base["params"] or {}).items() if k != "thinking"}:
                bad.append(p.name)
            if {k: v for k, v in a.items() if k != "model"} != {k: v for k, v in b.items() if k not in ("model", "embedding")}:
                bad.append(p.name + " (other keys)")
        hc = real.api_profiles_dir("haiku55_high_cache", ident) / "haiku55_high_cache"
        check(len(list(d.glob("agent_*.json"))) == 10 and not bad and "embedding" in json.loads((hc / "agent_01.json").read_text())
              and "embedding_block" in json.loads((d.parent / "haiku55_high_cache_noex.kit_spec.json").read_text()),
              f"profiles: qwen36 without the embedding block (haiku55_high_cache keeps it) {bad[:3]}")
        mk = overnight.Kit(_ns(plan="api", models=plan_models, out=str(Path(td) / "mock"), mock="http://127.0.0.1:18999/v1",
                               mock_anthropic="http://127.0.0.1:18998"))
        pm = json.loads((mk.api_profiles_dir("haiku55_high_cache_fixedex", ident) / "haiku55_high_cache_fixedex"
                         / "agent_02.json").read_text())
        check("embedding" not in pm and "url" not in pm["model"],
              "mock profiles: no model url (the relay), no embedding block")

        # run_stage_b's preflight through bench_wrappers (dry run): LM Studio's URL is a listener that counts connections,
        # the lms CLI a stand-in that records its calls. The noex step must reach neither; haiku55_high_cache does.
        hits = []
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(16)
        port = srv.getsockname()[1]

        def serve():
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    return
                hits.append(1)
                try:
                    conn.recv(4096)
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 11\r\n"
                                 b"Connection: close\r\n\r\n{\"data\":[]}")
                except OSError:
                    pass
                finally:
                    conn.close()
        threading.Thread(target=serve, daemon=True).start()
        lms_log = Path(td) / "lms_calls.txt"
        fake_lms = Path(td) / "lms"
        fake_lms.write_text(f"#!/bin/sh\necho \"$@\" >> '{lms_log}'\necho '[]'\n")
        fake_lms.chmod(0o755)
        results = {}
        for key in ("haiku55_high_cache_noex", "haiku55_high_cache"):
            k2 = overnight.Kit(_ns(plan="api", models=key, out=str(Path(td) / f"w_{key}"), mc_port=25999, mindserver_port=8999))
            k2.log = lambda msg="": None
            k2.api_key, k2.api_key_source = "sk-ant-FAKE-selftest-0123456789abcdef", "test"
            if key == "haiku55_high_cache":   # as prepare_api records it when LM Studio serves the embedding model
                k2.emb_state = {"server": f"http://127.0.0.1:{port}/v1", "model": "nomic", "available": True}
                k2.last_load = {"method": "api", "llm": "N/A", "embedding_argv": ["load", "nomic", "-y"]}
            else:
                def refuse(*a, **k):
                    raise AssertionError("LM Studio asked")
                k2.lms_cmd = refuse
                k2.listed_ids = refuse
                k2.prepare_api(key)
            cp = k2.write_cfg(f"B-{key}-K2-on", key, "on", None, ident)
            c2 = json.loads(cp.read_text())
            c2["lmstudio"]["base_url"] = f"http://127.0.0.1:{port}/v1"
            c2["mindcraft"]["dir"] = str(overnight.REPO)
            (Path(td) / f"c_{key}.json").write_text(json.dumps(c2))
            pd = k2.api_profiles_dir(key, ident)
            before = len(hits)
            lms_log.write_text("")
            r = subprocess.run([sys.executable, str(HERE / "bench_wrappers.py"), "stage_b", "--cfg", str(Path(td) / f"c_{key}.json"),
                                "--out-root", str(Path(td) / f"wout_{key}"), "--server-dir", str(Path(td) / "srv"),
                                "--profiles-dir", str(pd), "--lms-bin", str(fake_lms), "--key-stdin", "--", "--model", key,
                                "--k", "2", "--dry-run"],
                               capture_output=True, text=True, timeout=300, input="sk-ant-FAKE-k\n",
                               env={k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")})
            o = r.stdout + r.stderr
            probs = o.split("PREFLIGHT PROBLEMS:")[1].split("(dry run")[0] if "PREFLIGHT PROBLEMS:" in o else ""
            results[key] = (r.returncode, len(hits) - before, lms_log.read_text().strip(), probs, o[-400:])
        srv.close()
        rc, n, lc, probs, tail = results["haiku55_high_cache_noex"]
        check(rc == 0 and n == 0 and lc == "" and "does not list" not in probs and "profile missing" not in probs
              and "conversing prompt differs" not in probs,
              f"run_stage_b preflight for haiku55_high_cache_noex: 0 connections to LM Studio's URL, no lms call, "
              f"profiles accepted (rc {rc}, {n} connections, lms calls {lc!r})" + ("" if rc == 0 else f" {tail}"))
        rc2, n2, _, _, _ = results["haiku55_high_cache"]
        check(rc2 == 0 and n2 >= 1, f"control: the same preflight for haiku55_high_cache does reach LM Studio's URL "
              f"({n2} connections), so the counter works")

        # the condition record (bench_wrappers' API wrapper over common/conditions.py)
        cfg = json.loads((BENCH / "bench.config.json").read_text())
        cfg_api = json.loads(json.dumps(cfg))
        ids, recs = {}, {}
        for key in ("haiku55_high_cache", *modes):
            k3 = overnight.Kit(_ns(plan="api", models=key, out=str(Path(td) / "cond")))
            k3.log = lambda msg="": None
            profs = sorted((k3.api_profiles_dir(key, ident) / key).glob("agent_*.json"))[:2]
            cfg_api["models"][key] = {**api["models"][key], "identifier": ident}
            emb = {"configured": False, "available": False} if key in modes else {"available": True}
            wrapped = W.api_collect_conditions(C.collect_conditions, C._jsha, {"model": ident, "embedding": emb}, key)
            rec = wrapped(cfg_api, key, overnight.REPO, k3.arm_overrides("on", None, key), [str(x) for x in profs],
                          bench_root=BENCH, tick_rate=20)
            ids[key], recs[key] = rec["condition_id"], rec
        bad = []
        for key, mode in modes.items():
            rec = recs[key]
            cm = rec["conditions"]["model"]
            pci = (rec["effective_settings"].get("gates") or {}).get("promptContentInfo") or {}
            if not (rec["effective_settings"]["merged"].get("conversation_examples") == mode
                    and rec["conditions"]["settings"].get("conversation_examples") == mode
                    and pci.get("conversation_examples_mode") == mode
                    and cm.get("embedding_available") is False and cm.get("embedding_configured") is False
                    and rec["conditions"]["profiles"][0]["embedding"] == {"name": None}
                    and str(rec["lmstudio_load"].get("embedding_ps_row", "")).startswith("N/A: no embedding model")):
                bad.append((key, pci, cm))
        hrec = recs["haiku55_high_cache"]
        hcm = hrec["conditions"]["model"]
        hpci = (hrec["effective_settings"].get("gates") or {}).get("promptContentInfo") or {}
        check(not bad and "embedding_configured" not in hcm and hcm.get("embedding_available") is True
              and "conversation_examples_mode" not in hpci and "conversation_examples" not in hrec["conditions"]["settings"],
              f"condition record: the setting (settings, effective_settings, promptContentInfo gate), embedding_available "
              f"false and embedding_configured false; haiku55_high_cache's record has none of it {bad[:1]}")
        check(len(set(ids.values())) == 3, f"3 different condition_ids {ids}")


HIGH_CACHE_REQUEST = {"timeout_ms": 90000, "max_retries": 3}


def test_haiku_fixes() -> None:
    """11. 2026-11-27 kit fixes: the default API model, request timeout and retries, the summary gate, the cost prior."""
    print("11. Kit fixes 2026-11-27 (default model, timeouts, summary gate, measured cost prior)")
    import api_kit as K
    api = K.load_api_models()
    check(overnight.DEFAULT_API_MODEL == "haiku55_high_cache_noex" and overnight.DEFAULT_MODELS["api"] == overnight.DEFAULT_API_MODEL,
          f"--plan api defaults to --models {overnight.DEFAULT_API_MODEL} (one constant)")
    hc = [k for k in api["models"] if k.startswith("haiku55_high_cache")]
    check(len(hc) == 3 and all({**api["models"][k]["params"], **HIGH_CACHE_REQUEST} == api["models"][k]["params"]
                               and (api["models"][k].get("on_settings") or {}).get("summary_max_in_flight") == 0 for k in hc)
          and not any("timeout_ms" in (api["models"][k].get("params") or {}) for k in api["models"] if k not in hc),
          f"every haiku55_high_cache* entry has params timeout_ms 90000 / max_retries 3 and on_settings summary_max_in_flight 0 {hc}")
    claude = (overnight.REPO / "src" / "models" / "claude.js").read_text()
    check("max_retries, timeout_ms, stream, ...apiParams" in claude and "this.params.timeout_ms" in claude,
          "claude.js reads timeout_ms / max_retries and strips them from the request body")
    pr = api["cost_prior"]
    ph = K.prior_usd_per_agent_hour(api, "claude-haiku-5-5", "5m", "haiku55_high_cache_noex")
    check(pr["calls_per_agent_hour"] == 480 and pr["input_tokens_per_call"] == 7000 and pr["output_tokens_per_call"] == 190
          and abs(pr["cache_read_share"] - 0.70) < 1e-9 and 0.16 < ph < 0.20 and abs(pr["usd_per_decision"] - 0.00056) < 1e-9,
          f"cost_prior = the measured values: ${ph:.3f} per agent-hour for haiku55_high_cache_noex, $0.00056 per decision")
    r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "api"], capture_output=True, text=True)
    check(r.returncode == 0 and "API model haiku55_high_cache_noex" in r.stdout and "B-haiku55_high_cache_noex-K10-on" in r.stdout,
          "a dry run of --plan api without --models plans haiku55_high_cache_noex")


def test_campaign() -> None:
    """12. Campaign mode: campaign.py and common/decisions.py unit tests (test_campaign.py), the campaign dry run."""
    print("12. Campaign mode (campaign.py, common/decisions.py, --plan campaign dry run)")
    r = subprocess.run([sys.executable, str(HERE / "test_campaign.py")], capture_output=True, text=True, timeout=300)
    n_ok = r.stdout.count("\n  ok ")
    fails = [ln for ln in r.stdout.splitlines() if "FAIL" in ln]
    check(r.returncode == 0 and "ALL OK" in r.stdout and not fails,
          f"test_campaign.py: {n_ok} checks ok" + (f"; {fails[:3]}" if fails else "") + (r.stderr[-300:] if r.returncode else ""))
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "camp"
        cf = Path(td) / "c.json"
        cf.write_text(json.dumps(CAMPAIGN_EXAMPLE))
        pool = Path(td) / "pool"
        for i in (1, 2):
            w = pool / f"w{i:04d}"
            (w / "world").mkdir(parents=True)
            (w / "world_meta.json").write_text(json.dumps({"world_id": w.name, "pool_id": "selftest", "seed": str(-17 - i),
                                                           "screen": {"pass": True}}))
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "campaign", "--campaign",
                            str(cf), "--pool-root", str(pool.parent), "--out", str(out)], capture_output=True, text=True)
        txt = r.stdout + r.stderr
        order = re.findall(r"^\s+(w\d{4}__\w+)", r.stdout, re.M)
        check(r.returncode == 0 and order == ["w0001__smoke", "w0001__a", "w0001__b", "w0002__b", "w0002__a"]
              and not out.exists() and "chat_ingame" in txt,
              f"campaign dry run: smoke, then world blocks with the conditions rotated; nothing created {order} {txt[-300:] if r.returncode else ''}")
        bad = dict(CAMPAIGN_EXAMPLE, conditions=[{"name": "off", "settings": {"extended_commands": False}}])
        cf.write_text(json.dumps(bad))
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "campaign", "--campaign",
                            str(cf), "--pool-root", str(pool.parent), "--out", str(out)], capture_output=True, text=True)
        check(r.returncode == 2 and "extended_commands false is not allowed" in r.stdout + r.stderr,
              "a condition with extended_commands false is refused")
    sys.path.insert(0, str(BENCH / "common"))
    import conditions as C
    check("observer_names" in C.INFRA_SETTINGS and "chat_ingame" not in C.INFRA_SETTINGS,
          "observer_names (who watches) is infrastructure, not part of the condition_id; chat_ingame is part of it")


def test_cycle_kit() -> None:
    """13. Cycle mode in the kit with fake worlds."""
    print("13. Cycle mode in the kit (fake worlds: no Paper, no agents)")
    import campaign as CP
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        pools = td / "pools"
        for i in range(1, 7):
            w = pools / "cyc" / f"w{i:04d}"
            (w / "world").mkdir(parents=True)
            (w / "world_meta.json").write_text(json.dumps({"world_id": w.name, "pool_id": "cyc", "seed": str(1000 + i),
                                                           "screen": {"pass": True}}))
        camp = {"schema": "mcrec-campaign/1", "campaign_id": "cycself", "model": "haiku55_high_cache_noex", "k": 2,
                "pool": "cyc", "smoke_world": None, "lengths_cycle": [0.5, 1, 2], "until_budget": True,
                "stop": {"max_wall_factor": 2}, "base_arm": "on", "base_settings": {"chat_ingame": False},
                "world_setup": {"difficulty": "easy"}, "conditions": [{"name": "base", "settings": {}}],
                "budget": {"max_usd_total": 0.45, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
                "names": {"file": "common/names.json"}, "halt": {"notify": True},
                "recorder": {"observers": ["Watcher"], "spy_whispers": True}, "flashback": {"enabled": False},
                "disk": {"min_free_gb": 1}}
        cf = td / "c.json"
        cf.write_text(json.dumps(camp))
        out = td / "out"
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "campaign", "--campaign",
                            str(cf), "--pool-root", str(pools), "--out", str(out)], capture_output=True, text=True)
        txt = r.stdout + r.stderr
        check(r.returncode == 0 and "CYCLE MODE" in txt and "next: slot 1 = 0.5 days on w0001" in txt
              and "6 accepted worlds" in txt and not out.exists(),
              f"cycle dry run: mode, pool, next slot; nothing created {txt[-400:] if r.returncode else ''}")
        moral = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--dry-run", "--plan", "campaign",
                                "--campaign", str(HERE / "campaigns" / "moral_v1.json"), "--out", str(td / "m")],
                               capture_output=True, text=True)
        check("pool" in moral.stdout and "m1" in moral.stdout and not (td / "m").exists(),
              "moral_v1 dry run names its pool m1 (not made yet here) and creates nothing")

        kit = overnight.Kit(_ns(plan="campaign", campaign=str(cf), pool_root=str(pools), out=str(out), allow_battery=True,
                                no_recorder=True, gzip_logs="off", paper_lock=None, lock_owner="x", cell_max_attempts=3,
                                mc_port=25999, mindserver_port=8999, retries=0))
        out.mkdir()
        logs: list[str] = []
        kit.log = lambda m="": logs.append(str(m))
        n, errs = kit.campaign_load(overnight.REPO)
        check(not errs and CP.is_cycle(n) and n["_worlds"] == [f"w{i:04d}" for i in range(1, 7)], f"campaign loads {errs}")
        kit.camp_halt = None
        names = kit.campaign_names(n)
        check(names == kit.out / "names.json" and names.read_bytes() == (BENCH / "common" / "names.json").read_bytes()
              and kit.state["campaign"]["names_sha256"], "the names list is pinned in <out>/names.json")
        spend = [0.0]
        ran: list = []
        fate = {"w0002": "excluded"}

        def fake_run_cell(n_, cell, attempt, batch, ledger, rec_jar, fb_jar):
            rd = out / "worlds" / cell["cell"]
            rd.mkdir(parents=True)
            CP.ledger_append(ledger, {"batch": batch, "cell": cell["cell"], "world_id": cell["world"], "attempt": attempt,
                                      "event": "start", "kind": "cell", "slot": cell["slot"],
                                      "length_days": cell["game_days"], "run_dir": f"worlds/{cell['cell']}"})
            st = fate.get(cell["world"], "done")
            (rd / "run_meta.json").write_text(json.dumps({"status": "ok" if st == "done" else "error: agent_exit: x"}))
            usd = cell["game_days"] * 0.1
            spend[0] += usd
            ran.append((cell["world"], cell["game_days"], cell["slot"]))
            if st == "excluded":
                CP.mark_excluded(rd, "agent_exit: x")
                kit.camp_halt = f"{cell['cell']} excluded"
            CP.ledger_append(ledger, {"batch": batch, "cell": cell["cell"], "world_id": cell["world"], "attempt": attempt,
                                      "event": "end", "status": st, "kind": "cell", "usd": usd, "slot": cell["slot"],
                                      "length_days": cell["game_days"], "run_dir": f"worlds/{cell['cell']}"})
            return st
        kit.run_cell = fake_run_cell
        kit.campaign_spend = lambda: spend[0]
        ledger = out / "campaign_ledger.jsonl"
        counts: dict = {}
        e1 = kit.run_cycle(n, ledger, 1, None, None, counts)
        check(e1["code"] == 5 and ran == [("w0001", 0.5, 0), ("w0002", 1.0, 1)] and "w0002" in e1["detail"]
              and (out / "worlds" / "w0002__base" / "EXCLUDED").exists(),
              f"batch 1: w0001 (0.5 d) done, w0002 (1 d) excluded -> halt (code 5), no retry {ran} {e1}")
        kit.camp_halt = None
        e2 = kit.run_cycle(n, ledger, 2, None, None, counts)
        recs = CP.ledger_read(ledger)
        ends = [r for r in recs if r.get("event") in ("campaign_end", "halt")]
        check(ran[2:] == [("w0003", 1.0, 1)] and e2["code"] == 0 and e2["reason"] == "budget"
              and ends[-1]["event"] == "campaign_end" and ends[-1]["reason"] == "budget" and ends[0]["event"] == "halt",
              f"resume: w0003 takes the excluded 1-day slot; then the 2-day world (~$0.25) does not fit $0.45 with "
              f"$0.25 spent (the excluded world's $0.10 included) -> budget end, code 0 {ran[2:]} {e2}")
        # with the excluded spend left out the next world would have fit: $0.15 + $0.25 <= $0.45
        u, _ = CP.project_world_usd(n, 2, recs)
        check(abs(u - 0.25) < 1e-9 and 0.15 + u <= 0.45 < 0.25 + u, "the excluded world's spend decided the budget stop")
        # a world found open on resume (the kit was killed during it)
        CP.ledger_append(ledger, {"batch": 3, "cell": "w0004__base", "world_id": "w0004", "attempt": 1, "event": "start",
                                  "kind": "cell", "slot": 2, "length_days": 2, "run_dir": "worlds/w0004__base"})
        (out / "worlds" / "w0004__base").mkdir(parents=True)
        (out / "worlds" / "w0004__base" / "run_meta.json").write_text(json.dumps({"status": "running"}))
        n2 = dict(n, budget=dict(n["budget"], max_usd_total=10.0), max_worlds=3)
        e3 = kit.run_cycle(n2, ledger, 3, None, None, counts)
        recs = CP.ledger_read(ledger)
        w4 = [r for r in recs if r.get("cell") == "w0004__base" and r.get("event") == "end"]
        m4 = json.loads((out / "worlds" / "w0004__base" / "run_meta.json").read_text())
        check(w4 and w4[0]["status"] == "excluded" and "crashed" in w4[0]["exclude_reason"] and m4.get("excluded")
              and (out / "worlds" / "w0004__base" / "EXCLUDED").exists()
              and ran[3:] == [("w0005", 2.0, 2)] and e3["reason"] == "max_worlds" and e3["code"] == 0,
              f"open world on resume: excluded in place, its 2-day slot goes to w0005; then max_worlds 3 {ran[3:]} {e3}")
        st = CP.cycle_state(n2, recs, n2["_worlds"])
        check([r["world_id"] for r in st["done"]] == ["w0001", "w0003", "w0005"]
              and [r["length_days"] for r in st["done"]] == [0.5, 1.0, 2.0]
              and sorted(r["world_id"] for r in st["excluded"]) == ["w0002", "w0004"] and st["world"] == "w0006",
              "the finished worlds keep the cycle in order (0.5, 1, 2); excluded worlds are never run again")
        e4 = kit.run_cycle(dict(n2, max_worlds=None), ledger, 4, None, None, counts)
        check(ran[-1] == ("w0006", 0.5, 3) and len(ran) == 5 and e4["reason"] == "pool_exhausted" and e4["code"] == 4,
              f"without max_worlds the last pool world runs (slot 4 = 0.5 d), then the campaign pauses: pool exhausted "
              f"(code 4) {ran[-1]} {e4}")
        # the spend ledger counts an excluded world's API calls (worlds/ keeps it in place)
        kit2 = overnight.Kit(_ns(plan="campaign", out=str(td / "out2")))
        rd = td / "out2" / "worlds" / "w0009__base"
        (rd / "mindcraft").mkdir(parents=True)
        (rd / "EXCLUDED").write_text("EXCLUDED: x\n")
        (rd / "run_meta.json").write_text(json.dumps({"excluded": True, "plan": {"k": 1, "model": "haiku55_high_cache_noex"},
                                                      "t_mindcraft_start": 100.0, "t_end": 200.0,
                                                      "config_snapshot": {"_kit": {"api": {"model": "claude-haiku-5-5"}}}}))
        (rd / "mindcraft" / "Emily.jsonl").write_text(json.dumps({"event": "llm_call", "t_wall": 150.0, "ok": True,
                                                                  "model": "claude-haiku-5-5", "prompt_tokens": 7000,
                                                                  "input_tokens": 7000, "completion_tokens": 200}) + "\n")
        check(kit2.campaign_spend() > 0, f"campaign_spend counts an excluded world's calls (${kit2.campaign_spend():.5f})")
        old_argv = sys.argv
        sys.argv = ["overnight.py", "--plan", "campaign", "--campaign", "c.json", "--out", "runs/x", "--gzip-logs", "keep"]
        try:
            rc = kit.resume_command()
        finally:
            sys.argv = old_argv
        check(rc.endswith(f"./run_all.sh --plan campaign --gzip-logs keep --resume {kit.out}") and "--campaign" not in rc,
              f"resume command: the session's options, --resume instead of --campaign/--out ({rc})")
        line = CP.halt_line(e1["detail"], rc)
        check(line.startswith("CAMPAIGN HALTED: ") and "fix, then resume with" in line, "the halt line")


def test_parallel_kit() -> None:
    """14. Parallel worlds and the capacity ramp in the kit (fake worlds, fake Paper copies)."""
    print("14. Parallel worlds and the capacity ramp in the kit (fake worlds: no Paper, no agents)")
    import threading
    import time as _t
    import campaign as CP
    import relpaths as RP
    home = str(Path.home())
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        pools = td / "pools"
        for i in range(1, 9):
            w = pools / "par" / f"w{i:04d}"
            (w / "world").mkdir(parents=True)
            (w / "world_meta.json").write_text(json.dumps({"world_id": w.name, "pool_id": "par", "seed": str(2000 + i),
                                                           "screen": {"pass": True}}))
        camp = {"schema": "mcrec-campaign/1", "campaign_id": "parself", "model": "haiku55_high_cache_noex", "k": 2,
                "pool": "par", "smoke_world": None, "lengths_cycle": [0.5, 1], "until_budget": True,
                "parallel": {"worlds": 2}, "stop": {"max_wall_factor": 2}, "base_arm": "on",
                "base_settings": {"chat_ingame": False}, "world_setup": {"difficulty": "easy"},
                "conditions": [{"name": "base", "settings": {}}],
                "budget": {"max_usd_total": 5.0, "decisions_per_agent_hour_prior": 430, "usd_per_decision_prior": 0.00056},
                "halt": {"notify": False}, "recorder": {"observers": [], "spy_whispers": True},
                "flashback": {"enabled": False}, "disk": {"min_free_gb": 0}}
        cf = td / "c.json"
        cf.write_text(json.dumps(camp))
        # fake Paper source and a fake frozen tree
        cfg = overnight.load_config()
        src = td / "paper_src"
        src.mkdir()
        (src / cfg["server"]["paper_jar"]).write_text("not a jar")
        (src / "eula.txt").write_text("eula=true\n")
        (src / "bukkit.yml").write_text("settings:\n  connection-throttle: 4000\n")
        (src / "plugins").mkdir()
        out = td / "out"
        lockdir = td / ".paper_lock"
        kit = overnight.Kit(_ns(plan="campaign", campaign=str(cf), pool_root=str(pools), out=str(out), allow_battery=True,
                                no_recorder=True, gzip_logs="off", paper_lock=str(lockdir), lock_owner="selftest-par",
                                cell_max_attempts=3, mc_port=26111, mindserver_port=9111, retries=0, server_src=str(src),
                                guard_every_s=60))
        out.mkdir()
        logs: list[str] = []
        kit.log = lambda m="": logs.append(str(m))
        tree = kit.tree
        (tree / "src").mkdir(parents=True)
        (tree / "src" / "a.js").write_text("export const a = 1;\n")
        (tree / "main.js").write_text("// main\n")
        (tree / "settings.js").write_text("export default {};\n")
        (tree / "profiles").mkdir()
        (tree / "bots").mkdir()
        (tree / "bots" / "execTemplate.js").write_text("// t\n")
        (tree / "bots" / "Emily").mkdir()
        os.symlink(str(BENCH / "mindcraft-ce" / "node_modules"), tree / "node_modules")
        busy = __import__("socket").socket()
        busy.bind(("127.0.0.1", 26112))
        busy.listen(1)
        try:
            slots = kit.prepare_slots(3)
        finally:
            busy.close()
        ports = [p_ for sl in slots for p_ in (sl["mc_port"], sl["mindserver_port"])]
        props2 = (slots[1]["server_dir"] / "server.properties").read_text()
        check([sl["slot"] for sl in slots] == [1, 2, 3] and slots[0]["mc_port"] == 26111 and 26112 not in ports
              and len(set(ports)) == 6 and f"server-port={slots[1]['mc_port']}" in props2
              and slots[1]["server_dir"] == kit.out / "slots" / "s2" / "server_work" and slots[0]["server_dir"] == kit.server_dir
              and "connection-throttle: -1" in (slots[2]["server_dir"] / "bukkit.yml").read_text(),
              f"runner slots: slot 1 = server_work/, the busy port 26112 skipped, 6 distinct ports, own server.properties "
              f"{[(sl['mc_port'], sl['mindserver_port']) for sl in slots]}")
        t2 = slots[1]["tree"]
        check((t2 / "main.js").exists() and (t2 / "bots" / "execTemplate.js").exists() and not (t2 / "bots" / "Emily").exists()
              and (t2 / "node_modules").is_symlink()
              and overnight.conditions.tree_hash(t2, overnight.conditions.CODE_PATHS)["sha256_16"]
              == overnight.conditions.tree_hash(tree, overnight.conditions.CODE_PATHS)["sha256_16"],
              "slot trees: a copy of the frozen tree (same content hash, the bots' templates only, node_modules linked)")
        sj = json.loads((out / "slots.json").read_text())
        check(sj["worlds_at_once"] == 3 and len(sj["slots"]) == 3 and not RP.home_paths(sj)
              and [r["mc_port"] for r in sj["slots"]] == [sl["mc_port"] for sl in slots],
              "slots.json lists the slots with their ports (no home folder in it)")
        kit.prepare_slots(2)   # again: reuses the copies
        check(any("tree: reusing" in x for x in logs), "a resume reuses an equal slot tree")
        # the shared Paper lock
        check(kit.lock_enter() and lockdir.is_dir() and kit.lock_enter() and kit._lock_refs == 2, "lock: the first world takes it, the second shares it")
        kit.lock_exit()
        check(lockdir.is_dir(), "lock: still held while one world runs")
        kit.lock_exit()
        check(not lockdir.exists() and kit._lock_refs == 0, "lock: given back after the last world")
        # monitors: a HALT_TRIP line stops the other running worlds, not the failing one
        n, errs = kit.campaign_load(overnight.REPO)
        check(not errs and CP.parallel_worlds(n) == 2, f"parallel campaign loads {errs}")
        kit.camp_halt = None
        kit.camp_budget_stop = None
        kit.camp_rate, kit.camp_rate_src = 0.00056, "prior"
        ca = CP.cycle_cell(n, "w0001", 0, 0.5, 0.2)
        cb = CP.cycle_cell(n, "w0002", 1, 1.0, 0.4)
        ra, rb = out / "worlds" / ca["cell"], out / "worlds" / cb["cell"]
        ra.mkdir(parents=True)
        rb.mkdir(parents=True)
        ma, mb = kit.campaign_monitor(n, ca, ra), kit.campaign_monitor(n, cb, rb)
        kit.trip_hook(cb)("server ready\n")
        check(ma() is None and mb() is None and not (ra / "STOP_REQUEST").exists() and kit.halt_pending is None,
              "no halt: the monitors write nothing")
        kit.trip_hook(ca)("HALT_TRIP agent_exit: agent Emily exited (code null, signal SIGKILL)\n")
        ma(), mb()
        check(kit.halt_pending == {"cell": ca["cell"], "why": "agent_exit: agent Emily exited (code null, signal SIGKILL)"}
              and kit.halt_origin == ca["cell"] and (rb / "STOP_REQUEST").read_text().strip() == "stopped_by_halt"
              and not (ra / "STOP_REQUEST").exists() and ca["cell"] in kit.stopped_by_halt.get(cb["cell"], ""),
              "HALT_TRIP in w0001: w0002 gets STOP_REQUEST stopped_by_halt at its next poll; w0001 (stopping itself) none")
        kit.halt_pending, kit.halt_origin, kit.stopped_by_halt = None, None, {}
        (rb / "STOP_REQUEST").unlink()
        kit.camp_budget_stop = "budget: over"
        mb2 = kit.campaign_monitor(n, cb, rb)
        mb2()
        check((rb / "STOP_REQUEST").read_text().strip() == "budget_cap_exceeded",
              "a budget breach seen by one world's monitor stops every game-day world (budget_cap_exceeded)")
        kit.camp_budget_stop = None
        # the in-world guard of a game-day world (n is None) with decisions counted: it runs, and spend > cap stops it
        (rb / "STOP_REQUEST").unlink()
        (rb / "mindcraft").mkdir(exist_ok=True)
        (rb / "mindcraft" / "Emily.jsonl").write_text("".join(json.dumps({"event": "decision", "agent": "Emily",
                                                                          "t_wall": 1.0 + i, "command": "!stay"}) + "\n"
                                                              for i in range(5)))
        kit.a.guard_every_s = 0
        real_spend = kit.campaign_spend
        kit.campaign_spend = lambda: 4.0
        logs.clear()
        mg = kit.campaign_monitor(n, cb, rb)
        errs_before = [x for x in logs if "monitor error" in x]
        try:
            r_ = mg()
            ok_ = True
        except Exception as e:  # noqa: BLE001
            r_, ok_ = repr(e), False
        check(ok_ and r_ is None and not (rb / "STOP_REQUEST").exists() and any("budget guard: $4.0000 spent" in x for x in logs)
              and not errs_before, f"the game-day guard runs with decisions counted (no min(None, n) error) {r_}")
        kit.campaign_spend = lambda: 5.01
        mg2 = kit.campaign_monitor(n, cb, rb)
        mg2()
        check((rb / "STOP_REQUEST").read_text().strip() == "budget_cap_exceeded" and kit.camp_budget_stop,
              "spend > max_usd_total during a game-day world: STOP_REQUEST budget_cap_exceeded")
        kit.campaign_spend = real_spend
        kit.camp_budget_stop = None
        kit.a.guard_every_s = 60
        import shutil as _sh
        _sh.rmtree(out / "worlds")
        # run_cell's classification with a fake world process (run_world replaced by a fake run_meta)
        ledger = out / "campaign_ledger.jsonl"
        fake_status = {}

        def fake_proc(cmd, log_path, timeout, cwd, env=None, monitor=None, stdin_data=None, line_hook=None):
            cell_name = cmd[cmd.index("--cell") + 1]
            rd = out / "worlds" / cell_name
            st = fake_status[cell_name]
            (rd / "mindcraft").mkdir(parents=True, exist_ok=True)
            reason = st.split(": ")[1] if st.startswith(("error: ", "stopped: ")) else "game_days_reached"
            (rd / "run_meta.json").write_text(json.dumps({"status": st, "k": 2, "stop": {"reason": reason.split(":")[0],
                                                                                        "decisions_at_stop": {"A": 3, "B": 4}},
                                                          "agents": [{"name": "A"}, {"name": "B"}]}))
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(f"run folder {rd}\n")
            return 0
        kit.run_proc = fake_proc
        kit.a.paper_lock = None
        kit.halt_pending = {"cell": "w0009__base", "why": "agent_exit: x"}
        kit.halt_origin = "w0009__base"
        kit.stopped_by_halt[cb["cell"]] = "w0009__base: agent_exit: x"
        fake_status[cb["cell"]] = "stopped: stopped_by_halt"
        cb["_slot"] = slots[1]
        r1 = kit.run_cell(n, cb, 1, 1, ledger, None, None)
        recs = CP.ledger_read(ledger)
        e1 = [r for r in recs if r.get("event") == "end"][-1]
        s1 = [r for r in recs if r.get("event") == "start"][-1]
        mk = (out / "worlds" / cb["cell"] / "EXCLUDED").read_text()
        check(r1 == "stopped_by_halt" and e1["status"] == "excluded" and e1["stop_reason"] == "stopped_by_halt"
              and e1["stopped_by_halt"] is True and e1["exclusion_policy"] == CP.STOPPED_BY_HALT_POLICY
              and "w0009__base" in e1["halted_by"] and kit.camp_halt is None and "stopped_by_halt" in mk
              and s1["runner_slot"] == 2 and s1["mc_port"] == slots[1]["mc_port"],
              f"run_cell: a world stopped by the halt is excluded as stopped_by_halt (not an error, no new halt; the "
              f"choice in the ledger), started in runner slot 2 ({r1}, {e1.get('stop_reason')})")
        cfgs = sorted((out / "configs").glob(f"{cb['cell']}__a1.json"))
        ctext = cfgs[0].read_text() if cfgs else ""
        cj = json.loads(ctext) if ctext else {}
        check(ctext and home not in ctext and cj["mindcraft"]["dir"] == RP.rec_path(slots[1]["tree"])
              and (BENCH / cj["mindcraft"]["dir"]).resolve() == slots[1]["tree"].resolve()
              and cj["server"]["properties"]["server-port"] == str(slots[1]["mc_port"])
              and cj["mindcraft"]["mindserver_port"] == slots[1]["mindserver_port"] and cj["_kit"]["runner_slot"] == 2,
              "the world's config: slot 2's tree (relative to BENCH, resolves), ports; no home folder in it")
        ks = json.loads((out / "worlds" / cb["cell"] / "kit_step.json").read_text())
        check(not RP.home_paths(ks) and ks["runner_slot"] == 2 and "_slot" not in ks["cell"],
              "kit_step.json: no home folder, the runner slot (not the slot's paths)")
        kit.halt_pending, kit.halt_origin, kit.stopped_by_halt = None, None, {}
        fake_status[ca["cell"]] = "error: agent_exit: agent A exited"
        ca["_slot"] = slots[0]
        r2 = kit.run_cell(n, ca, 1, 1, ledger, None, None)
        e2 = [r for r in CP.ledger_read(ledger) if r.get("event") == "end"][-1]
        check(r2 == "excluded" and e2["status"] == "excluded" and not e2.get("stopped_by_halt")
              and kit.camp_halt and ca["cell"] in kit.camp_halt and kit.halt_origin == ca["cell"],
              f"run_cell: its own error excludes the world and halts the campaign ({kit.camp_halt})")
        kit.camp_halt, kit.halt_origin = None, None
        capc = CP.capacity_cell(n, "w0003", 2, 1, 0.05, 0.01)
        fake_status[capc["cell"]] = "error: paper_freeze: no reply"
        capc["_slot"] = slots[1]
        r3 = kit.run_cell(n, capc, 1, 1, ledger, None, None)
        e3 = [r for r in CP.ledger_read(ledger) if r.get("event") == "end"][-1]
        check(r3 == "failed" and e3["kind"] == "capacity" and e3["w"] == 2 and (out / "worlds" / capc["cell"]).is_dir()
              and not (out / "worlds" / capc["cell"] / "EXCLUDED").exists() and kit.camp_halt is None,
              "a capacity world that fails is kept as it is (not excluded, not set aside, no campaign halt)")
        st_txt = (out / "state.json").read_text() if (out / "state.json").exists() else ""
        kit.save_state()
        st_txt = (out / "state.json").read_text()
        check(home not in st_txt, "state.json without the home folder")
        # the scheduler with two fake worlds at once
        _sh.rmtree(out / "worlds")
        ledger.unlink()
        kit.run_cell = None
        ran: list = []
        lk = threading.Lock()
        spend = {"usd": 0.0}
        fate: dict = {"w0002": "fails"}

        def fake_run_cell(n_, cell, attempt, batch, ledger_, rec_jar, fb_jar):
            rd = out / "worlds" / cell["cell"]
            rd.mkdir(parents=True)
            CP.ledger_append(ledger_, {"batch": batch, "cell": cell["cell"], "world_id": cell["world"], "attempt": 1,
                                       "event": "start", "kind": "cell", "slot": cell["slot"],
                                       "length_days": cell["game_days"], "runner_slot": cell["_slot"]["slot"],
                                       "run_dir": f"worlds/{cell['cell']}"})
            with lk:
                ran.append((cell["world"], cell["slot"], cell["_slot"]["slot"], _t.time()))
            f = fate.get(cell["world"], "done")
            t_end = _t.time() + 8
            status, extra, ret = "done", {}, "done"
            if f == "fails":
                while _t.time() < t_end and sum(1 for r in ran if r[3]) < 2:
                    _t.sleep(0.05)
                _t.sleep(0.3)
                kit.trip_hook(cell)("HALT_TRIP agent_exit: x\n")
                _t.sleep(0.3)
                CP.mark_excluded(rd, "agent_exit: x")
                kit.set_halt(f"{cell['cell']} did not end ok and is excluded: agent_exit: x", cell["cell"])
                status, ret = "excluded", "excluded"
            else:
                while _t.time() < t_end and not kit.halt_active(cell["cell"]) and f != "quick":
                    _t.sleep(0.05)
                    if f == "done" and _t.time() > t_end - 7.5:
                        break
                if kit.halt_active(cell["cell"]):
                    status, ret = "excluded", "stopped_by_halt"
                    extra = {"stopped_by_halt": True, "halted_by": kit.halt_active(cell["cell"]),
                             "exclusion_policy": CP.STOPPED_BY_HALT_POLICY, "stop_reason": "stopped_by_halt"}
                    CP.mark_excluded(rd, "stopped_by_halt: x", {"stopped_by_halt": True})
            usd = 0.05
            spend["usd"] += usd
            CP.ledger_append(ledger_, {"batch": batch, "cell": cell["cell"], "world_id": cell["world"], "attempt": 1,
                                       "event": "end", "status": status, "kind": "cell", "usd": usd, "slot": cell["slot"],
                                       "length_days": cell["game_days"], "run_dir": f"worlds/{cell['cell']}", **extra})
            return ret
        kit.run_cell = fake_run_cell
        kit.campaign_spend = lambda: spend["usd"]
        kit.spend_by_dir = lambda: {}
        fate = {"w0001": "slow", "w0002": "fails"}
        counts: dict = {}
        kit.slots = slots[:2]
        e1 = kit.run_cycle(n, ledger, 1, None, None, counts)
        recs = CP.ledger_read(ledger)
        starts = [r for r in recs if r.get("event") == "start"]
        ends = [r for r in recs if r.get("event") == "end"]
        hl = [r for r in recs if r.get("event") == "halt"]
        overlap = len(starts) == 2 and recs.index(starts[1]) < recs.index(ends[0]) if len(ends) else False
        check(e1["code"] == 5 and overlap and sorted(r["runner_slot"] for r in starts) == [1, 2]
              and [r["slot"] for r in starts] == [0, 1] and counts.get("excluded") == 1 and counts.get("stopped_by_halt") == 1,
              f"two worlds at once (slots 1 and 2, cycle slots 0 and 1); w0002 fails -> both stop, code 5 {e1} {counts}")
        check(hl and hl[0]["halted_by"] == "w0002__base" and hl[0]["stopped_by_halt"] == ["w0001__base"]
              and hl[0]["stopped_by_halt_policy"] == CP.STOPPED_BY_HALT_POLICY and hl[0]["parallel_worlds"] == 2
              and "w0002__base" in hl[0]["errors"][0] and "w0002" in e1["detail"] and "w0001" not in e1["detail"],
              f"the halt record names the error world, the stopped_by_halt world and the policy {hl[:1]}")
        kit.camp_halt = None
        fate = {}
        e2 = kit.run_cycle(dict(n, max_worlds=2), ledger, 2, None, None, counts)
        recs = CP.ledger_read(ledger)
        st2 = [r for r in recs if r.get("event") == "start" and r.get("batch") == 2]
        check(e2["code"] == 0 and e2["reason"] == "max_worlds" and [(r["world_id"], r["slot"]) for r in st2]
              == [("w0003", 0), ("w0004", 1)],
              f"resume: the freed cycle slots 0 and 1 go to the next pool worlds w0003, w0004 in order; max_worlds {e2}")
        # the budget holds a world back while the running world's reservation leaves no room
        ledger.unlink()
        _sh.rmtree(out / "worlds")
        ran.clear()
        spend["usd"] = 0.0
        fate = {"w0001": "slow"}
        u, _ = CP.project_world_usd(n, 0.5, [])
        nb = dict(n, budget=dict(n["budget"], max_usd_total=u * 2.6), max_worlds=2)
        e3 = kit.run_cycle(nb, ledger, 1, None, None, {})
        recs = CP.ledger_read(ledger)
        starts = [r for r in recs if r.get("event") == "start"]
        ends = [r for r in recs if r.get("event") == "end"]
        check(len(starts) == 2 and recs.index(starts[1]) > recs.index(ends[0]) and e3["reason"] == "max_worlds"
              and any("waiting for 1 running world" in x for x in logs),
              f"budget ${u * 2.6:.3f}: the 1-day world (~${2 * u:.3f}) waits while the first world reserves ${u:.3f}; "
              f"once it has ended ($0.05 spent, measured cost) it fits {e3}")
        kit.campaign_spend = overnight.Kit.campaign_spend.__get__(kit)
        # log lines, the resume command
        lg = overnight.Log(td / "kit_log.txt")
        lg(f"$ python {BENCH}/x.py --out {out}")
        lt = (td / "kit_log.txt").read_text()
        check(home not in lt and "~/" in lt or not str(BENCH).startswith(home), f"kit_log.txt shows the home folder as ~ ({lt.strip()[:80]})")
        old_argv = sys.argv
        sys.argv = ["overnight.py", "--plan", "campaign", "--campaign", "c.json", "--out", str(out)]
        try:
            rc = kit.resume_command()
        finally:
            sys.argv = old_argv
        check(home not in rc and rc.startswith("cd ~/") and "--resume" in rc, f"resume command without the home folder ({rc[:110]})")
        # the capacity dry run and one ramp step's metrics from fake run folders
        capout = td / "capout"
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--plan", "capacity", "--campaign", str(cf),
                            "--pool-root", str(pools), "--out", str(capout), "--ramp-max", "3", "--dry-run"],
                           capture_output=True, text=True)
        txt = r.stdout + r.stderr
        check(r.returncode == 0 and "COST ESTIMATE" in txt and "W=3: $" in txt and "6 x 1 x 20/60 x 2 x 430 x $0.00056" in txt
              and "TPS over its day < 19.5" in txt and "more than 15% below W=1" in txt and not capout.exists()
              and home not in txt, f"capacity dry run: cost estimate (formula), stop rules; nothing created {txt[-300:] if r.returncode else ''}")
        r = subprocess.run([sys.executable, str(HERE / "overnight.py"), "--plan", "capacity", "--campaign", str(cf),
                            "--pool-root", str(pools), "--out", str(capout), "--ramp-max", "9", "--dry-run"],
                           capture_output=True, text=True)
        check(r.returncode == 2 and "--ramp-max must be 1..8" in r.stdout, "capacity: --ramp-max above 8 refused")
        kit2 = overnight.Kit(_ns(plan="capacity", campaign=str(cf), pool_root=str(pools), out=str(td / "cap2"),
                                 allow_battery=True, no_recorder=True, gzip_logs="off", paper_lock=None, lock_owner="x",
                                 mc_port=26211, mindserver_port=9211, ramp_max=2, ramp_days=0.05, ramp_rules=None))
        (td / "cap2").mkdir()
        kit2.log = lambda m="": logs.append(str(m))
        kit2.slots = [dict(sl) for sl in slots[:2]]
        n2, _ = kit2.campaign_load(overnight.REPO)
        rules, _ = CP.capacity_rules()

        def fake_cap_cell(n_, cell, attempt, batch, ledger_, rec_jar, fb_jar):
            rd = td / "cap2" / "worlds" / cell["cell"]
            (rd / "mindcraft").mkdir(parents=True)
            tps = 20.0 if cell["slot"] == 0 else 19.2
            (rd / "run_meta.json").write_text(json.dumps({"status": "ok", "k": 2, "stop": {"reason": "game_days_reached",
                                                          "wall_s": 60.0, "decisions_at_stop": {"A": 6, "B": 6}},
                                                          "clock_at_agents_start": {"wall": 0.0, "gametime": 0},
                                                          "clock_at_stop": {"wall": 60.0, "gametime": int(tps * 60)},
                                                          "halt": {"verdicts": {}, "counts": {}}}))
            n429 = 2 if cell["slot"] == 1 else 0
            (rd / "mindcraft" / "A.jsonl").write_text("".join(json.dumps({"event": "llm_call", "ok": True, "latency_s": 0.5,
                                                                          "t_wall": i, "http_errors": [429] if i < n429 else []})
                                                              + "\n" for i in range(50)))
            return "done"
        kit2.run_cell = fake_cap_cell
        led2 = td / "cap2" / "campaign_ledger.jsonl"
        plan = CP.capacity_plan(n2, 2, 0.05)
        rec1 = kit2.run_capacity_step(n2, 1, plan[0]["cells"], 1, led2, None, None, rules, None)
        rec2 = kit2.run_capacity_step(n2, 2, plan[1]["cells"], 1, led2, None, None, rules, rec1)
        check(rec1["stop_reasons"] == [] or all(x.startswith(("memory_pressure", "swap")) for x in rec1["stop_reasons"]),
              f"ramp step W=1 from fake run folders: TPS 20, 360 decisions/agent-hour (machine rules aside) {rec1['stop_reasons']}")
        check(any(x.startswith("tps:") and "w0002__capW2" in x for x in rec2["stop_reasons"])
              and any(x.startswith("api_errors:") for x in rec2["stop_reasons"]) and rec2["calls"] == 100
              and rec2["calls_429_529"] == 2 and (td / "cap2" / "capacity" / "W2_machine.csv").exists()
              and [r["event"] for r in CP.ledger_read(led2)] == ["capacity_step_start", "capacity_step"] * 2,
              f"ramp step W=2: the second world's 19.2 TPS and 2% 429s stop the ramp; machine samples kept {rec2['stop_reasons']}")
        kit2.capacity_summary(n2, rules, 2, 0.05, [rec1, rec2], {"reason": "limit", "w": 2, "recommended_w": 1})
        md = (td / "cap2" / "capacity_summary.md").read_text()
        check("| 2 | 2/2 |" in md and "recommended worlds at once: 1" in md and home not in md,
              "capacity_summary.md: the table and the recommended number of worlds")


def test_relay() -> None:
    print("\n15. the API relay (api_relay.py, Q76a): fake upstream on loopback, no network")
    import http.client
    import http.server
    import threading
    import api_kit as K
    import api_relay as R
    import bench_wrappers as W
    key = "sk-ant-FAKE-relay-" + "7" * 24
    seen: list[dict] = []

    class Up(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):  # noqa: ANN002
            return

        def _send(self, status, obj, extra=()):
            body = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            for k, v in extra:
                self.send_header(k, v)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("content-length") or 0))
            hdr = {k.lower(): v for k, v in self.headers.items()}
            body = json.loads(raw or b"{}")
            seen.append({"path": self.path, "headers": hdr, "body": body})
            if hdr.get("x-api-key") != key:
                return self._send(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
            if "please 429" in json.dumps(body):
                return self._send(429, {"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}},
                                  [("retry-after", "7"), ("x-should-retry", "true"), ("request-id", "req_up_429")])
            self._send(200, {"id": "msg_x", "type": "message", "role": "assistant", "model": body.get("model"),
                             "content": [{"type": "text", "text": "hi"}], "stop_reason": "end_turn",
                             "usage": {"input_tokens": 100, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 50,
                                       "output_tokens": 20, "output_tokens_details": {"thinking_tokens": 5}}},
                       [("request-id", "req_up_1"), ("anthropic-ratelimit-tokens-remaining", "999")])

    up = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Up)
    up.daemon_threads = True
    threading.Thread(target=up.serve_forever, daemon=True).start()
    upstream = f"http://127.0.0.1:{up.server_address[1]}"

    def call(port, token, body, path="/v1/messages", method="POST", headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        raw = json.dumps(body).encode() if body is not None else b""
        h = {"content-type": "application/json", "anthropic-version": "2023-06-01", **(headers or {})}
        if token:
            h["x-api-key"] = token
        c.request(method, path, body=raw, headers=h)
        r = c.getresponse()
        data = r.read()
        hd = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        try:
            j = json.loads(data)
        except ValueError:
            j = None
        return r.status, hd, j

    good = {"model": "claude-haiku-5-5", "max_tokens": 16000,
            "system": [{"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": [{"type": "text", "text": "hello there"}]},
                         {"role": "system", "content": "state"}],
            "thinking": {"type": "adaptive", "display": "summarized"}, "output_config": {"effort": "high"}}
    api_models = K.load_api_models()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        rd = td / "run"
        relay = R.Relay(key, "claude-haiku-5-5", ["Emily", "Kenji"], rd / "relay.jsonl", upstream=upstream)
        url = relay.start()
        port = int(url.rsplit(":", 1)[1])
        tE = relay.tokens["Emily"]
        check(url.startswith("http://127.0.0.1:") and sorted(relay.tokens) == ["Emily", "Kenji"]
              and tE != relay.tokens["Kenji"] and re.match(r"^sk-ant-relay-[0-9a-f]{40}$", tE) is not None,
              "relay: listens on 127.0.0.1 only, one random token per agent")
        st, hd, j = call(port, tE, good, headers={"x-bench-purpose": "conversation", "anthropic-beta": "some-beta-2026",
                                                   "x-stainless-retry-count": "0"})
        uh = seen[-1]["headers"] if seen else {}
        check(st == 200 and (j or {}).get("content", [{}])[0].get("text") == "hi" and hd.get("request-id") == "req_up_1"
              and hd.get("anthropic-ratelimit-tokens-remaining") == "999" and uh.get("x-api-key") == key
              and uh.get("anthropic-version") == "2023-06-01" and uh.get("anthropic-beta") == "some-beta-2026"
              and uh.get("x-stainless-retry-count") == "0" and "x-bench-purpose" not in uh
              and tE not in json.dumps(uh) and seen[-1]["body"] == good and seen[-1]["path"] == "/v1/messages",
              "relay: a good request reaches the upstream unchanged with the real key (not the token or the purpose "
              "header; anthropic-version / -beta and the SDK headers pass); the response and its headers come back")
        st, hd, j = call(port, tE, {**good, "messages": [{"role": "user", "content": "please 429"}]})
        check(st == 429 and hd.get("retry-after") == "7" and hd.get("x-should-retry") == "true"
              and (j or {}).get("error", {}).get("type") == "rate_limit_error",
              "relay: an upstream error status comes back unchanged with retry-after (the SDK retries as before)")
        n_up = len(seen)
        doc_url = {"type": "document", "source": {"type": "url", "url": "https://example.org/a.pdf"}}
        cases = [
            ("unknown token", "sk-ant-relay-" + "0" * 40, good, "/v1/messages", "POST", 401),
            ("no token", None, good, "/v1/messages", "POST", 401),
            ("the real key used as a token", key, good, "/v1/messages", "POST", 401),
            ("another model", tE, {**good, "model": "claude-opus-5-5"}, "/v1/messages", "POST", 403),
            ("count_tokens", tE, good, "/v1/messages/count_tokens", "POST", 403),
            ("models list", tE, None, "/v1/models", "GET", 403),
            ("a query string", tE, good, "/v1/messages?beta=true", "POST", 403),
            ("files", tE, good, "/v1/files", "POST", 403),
            ("max_tokens 16001", tE, {**good, "max_tokens": 16001}, "/v1/messages", "POST", 403),
            ("stream", tE, {**good, "stream": True}, "/v1/messages", "POST", 403),
            ("a web fetch tool", tE, {**good, "tools": [{"type": "web_fetch_20250910", "name": "web_fetch"}]}, "/v1/messages", "POST", 403),
            ("MCP servers", tE, {**good, "mcp_servers": [{"type": "url", "url": "https://example.org/mcp", "name": "x"}]}, "/v1/messages", "POST", 403),
            ("an image by URL", tE, {**good, "messages": [{"role": "user", "content": [{"type": "image", "source": {"type": "url", "url": "https://example.org/x.png"}}]}]}, "/v1/messages", "POST", 403),
            ("a document by URL", tE, {**good, "messages": [{"role": "user", "content": [doc_url]}]}, "/v1/messages", "POST", 403),
            ("a service tier", tE, {**good, "service_tier": "priority"}, "/v1/messages", "POST", 403),
        ]
        bad = []
        for what, tok, body, path, method, want in cases:
            st, hd, j = call(port, tok, body, path, method)
            if st != want or (j or {}).get("error", {}).get("type") != "relay_refused":
                bad.append(f"{what}: {st} {j}")
        check(not bad and len(seen) == n_up,
              f"relay: {len(cases)} requests refused (relay_refused: an unknown token or the real key 401; another model, "
              f"another path, max_tokens over 16000, stream, tools, MCP, URL sources, service tier 403); none reached "
              f"the upstream {bad[:3]}")
        st, hd, j = call(up.server_address[1], tE, good)
        check(st == 401 and (j or {}).get("error", {}).get("type") == "authentication_error",
              "relay: an agent's token sent straight to the API (the fake upstream) is rejected: it is useless outside the relay")
        import socket as _so
        with _so.socket() as so:
            so.bind(("127.0.0.1", 0))
            dead = so.getsockname()[1]
        relay2 = R.Relay(key, "claude-haiku-5-5", ["Emily"], td / "run2" / "relay.jsonl", upstream=f"http://127.0.0.1:{dead}")
        u2 = relay2.start()
        st, hd, j = call(int(u2.rsplit(":", 1)[1]), relay2.tokens["Emily"], good)
        relay2.stop()
        r2 = [json.loads(x) for x in (td / "run2" / "relay.jsonl").read_text().splitlines()]
        check(st == 502 and (j or {}).get("error", {}).get("type") == "api_error"
              and any(x.get("upstream_error") for x in r2 if x["event"] == "relay"),
              "relay: an upstream it cannot reach gives a 502 api_error (the SDK retries it), logged")
        try:
            R.Relay(key, "m", [], td / "x.jsonl", upstream="http://10.0.0.5:80")
            remote_http = False
        except ValueError:
            remote_http = True
        check(remote_http, "relay: plain http only to a loopback upstream (the mock); the real upstream is https")
        relay.stop()
        text = (rd / "relay.jsonl").read_text()
        recs = [json.loads(x) for x in text.splitlines()]
        rel = [x for x in recs if x["event"] == "relay"]
        leaks = [w for w in [key, tE, relay.tokens["Kenji"], "hello there", "please 429", "sys"] if w in text]
        check(not leaks, f"relay log: never the key, a token or a request body {leaks}")
        first = rel[0] if rel else {}
        check(recs[0]["event"] == "relay_start" and recs[0]["agents"] == ["Emily", "Kenji"] and recs[-1]["event"] == "relay_stop"
              and first.get("agent") == "Emily" and first.get("purpose") == "conversation" and first.get("status") == 200
              and first.get("usage", {}).get("input_tokens") == 100 and first.get("usage", {}).get("thinking_tokens") == 5
              and first.get("model") == "claude-haiku-5-5" and first.get("max_tokens") == 16000
              and isinstance(first.get("latency_s"), float) and first.get("retry_count") == "0"
              and rel[1].get("status") == 429 and rel[1].get("error_type") == "rate_limit_error" and rel[1].get("purpose") is None
              and sum(1 for x in rel if x.get("refused")) == len(cases) and recs[-1]["refused"] == len(cases)
              and [x["agent"] for x in rel[2:5]] == [None, None, None] and rel[5]["agent"] == "Emily",
              "relay log: relay_start (port, agents), one record per request (agent, purpose, status, usage, latency, "
              "refusal reason), relay_stop with counts")
        (rd / "mindcraft").mkdir()
        price = K.pricing_for("claude-haiku-5-5", api_models)
        one = K.call_cost_usd({"ok": True, "input_tokens": 100, "cache_read_input_tokens": 1000,
                               "cache_creation_input_tokens": 50, "completion_tokens": 20}, price)
        spend = K.run_usd(rd, [], api_models)
        llm_more = [{"event": "llm_call", "ok": True, "model": "claude-haiku-5-5", "input_tokens": 100000, "completion_tokens": 0}]
        spend2 = K.run_usd(rd, llm_more, api_models)
        check(abs(spend["usd_relay"] - one) < 1e-12 and spend["usd"] == spend["usd_relay"] and spend["usd_llm_call"] == 0.0
              and spend["relay_calls"] == len(rel) and spend2["usd"] == spend2["usd_llm_call"] > one,
              f"api_kit: the relay's usage is priced (${one:.6f} for the one billed call); the spend is the larger of "
              f"llm_call and relay")
        (rd / "mindcraft" / "Emily.jsonl").write_text(json.dumps({"event": "sandbox_denied", "source": "code", "marker": "EPERM"}) + "\n"
                                                     + json.dumps({"event": "decision"}) + "\n")
        sd = K.count_sandbox_denied(rd)
        check(sd["agent_records"] == 1 and sd["relay_refusals"] == len(cases) and sd["total"] == len(cases) + 1
              and sd["by_agent"].get("Emily") == 1 + len(cases) - 3 and sd["by_agent"].get("?") == 3,
              f"api_kit: sandbox walls counted (agent sandbox_denied records + relay refusals, by agent) {sd}")

        # bench_wrappers' shim: the relay starts with Mindcraft; Mindcraft gets the dummy key, the URL and the tokens
        probe = td / "tree"
        probe.mkdir()
        (probe / "main.js").write_text(
            "console.log(JSON.stringify({key: process.env.ANTHROPIC_API_KEY, base: process.env.ANTHROPIC_BASE_URL,"
            " relay: process.env.BENCH_RELAY_URL, tokens: JSON.parse(process.env.BENCH_RELAY_TOKENS || '{}'),"
            " other: Object.keys(process.env).filter(k => k.startsWith('ANTHROPIC_')).sort()}))")
        profs = []
        for nm in ("Emily", "Kenji"):
            pp = td / f"agent_{nm}.json"
            pp.write_text(json.dumps({"name": nm, "model": {"api": "anthropic", "model": "claude-haiku-5-5"}}))
            profs.append(str(pp))
        run3 = td / "run3"
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}, "ANTHROPIC_AUTH_TOKEN": "t",
               "PROFILES": json.dumps(profs), "BENCH_LOG_DIR": str(run3 / "mindcraft")}
        shim = W.subprocess_with_relay(key, "claude-haiku-5-5", upstream)
        pr = shim.Popen(["node", "main.js"], cwd=probe, env=env, stdout=subprocess.PIPE, text=True)
        out = pr.communicate()[0]
        o = json.loads(out)
        rport = int(str(o.get("relay")).rsplit(":", 1)[1])
        st, _, _ = call(rport, o["tokens"].get("Kenji"), good, headers={"x-bench-purpose": "coding"})
        W.stop_relays()
        r3 = [json.loads(x) for x in (run3 / "relay.jsonl").read_text().splitlines()]
        check(o["key"] == W.RELAY_MAIN_DUMMY and o["base"] == o["relay"] and o["relay"].startswith("http://127.0.0.1:")
              and sorted(o["tokens"]) == ["Emily", "Kenji"] and key not in out
              and o["other"] == ["ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"] and st == 200
              and [x.get("agent") for x in r3 if x["event"] == "relay"] == ["Kenji"] and r3[-1]["event"] == "relay_stop",
              f"bench_wrappers: Mindcraft gets only the dummy key, the relay URL and the agents' tokens (no key, no other "
              f"ANTHROPIC_*); the relay logs into <run>/relay.jsonl {o.get('other')}")
        (probe / "keys.json").write_text("{}")
        try:
            shim.Popen(["node", "main.js"], cwd=probe, env=env, stdout=subprocess.PIPE, text=True)
            refused_keys = False
        except RuntimeError:
            refused_keys = True
        (probe / "keys.json").rename(probe / "keys.json.moved_by_selftest")
        Path(profs[1]).write_text(json.dumps({"name": "Kenji", "note": key}))
        try:
            shim.Popen(["node", "main.js"], cwd=probe, env=env, stdout=subprocess.PIPE, text=True)
            refused_prof = False
        except RuntimeError:
            refused_prof = True
        W.stop_relays()
        check(refused_keys and refused_prof, "bench_wrappers: Mindcraft is not started from a tree with keys.json, or "
                                             "with the key in a profile")
        # guard_mock: a mock profile with a model url would bypass the relay
        pdir = td / "profiles"
        (pdir / "m").mkdir(parents=True)
        cfgm = {"_kit": {"mock": True, "api": {"base_url": "http://127.0.0.1:18998", "model_key": "m"}},
                "lmstudio": {"base_url": "http://127.0.0.1:18999/v1"}}
        verdicts = []
        for url_ in (None, "http://127.0.0.1:18998"):
            blk = {"api": "anthropic", "model": "claude-haiku-5-5"}
            if url_:
                blk["url"] = url_
            (pdir / "m" / "agent_01.json").write_text(json.dumps({"name": "a", "model": blk}))
            try:
                W.guard_mock(cfgm, str(td / "fake_lms"), str(pdir))
                verdicts.append("ok")
            except SystemExit:
                verdicts.append("refused")
        check(verdicts == ["ok", "refused"], f"guard_mock: a mock profile without a url passes, one with a url "
                                            f"(bypassing the relay) is refused {verdicts}")
    up.shutdown()


CAMPAIGN_EXAMPLE = {"schema": "mcrec-campaign/1", "campaign_id": "selftest", "model": "haiku55_high_cache_noex", "k": 2,
                    "pool": "pool", "worlds": {"from_pool": 2}, "smoke_world": "w0001",
                    "stop": {"decisions_per_agent": 15, "count": "non_empty", "when": "all", "max_wall_min": 20},
                    "base_arm": "on", "base_settings": {"chat_ingame": False},
                    "world_setup": {"difficulty": "easy", "border": {"size": 256, "center": "spawn"},
                                    "spawn": {"layout": "ring", "radius": 12}},
                    "conditions": [{"name": "a", "settings": {}}, {"name": "b", "settings": {"num_examples": 2}}],
                    "order": {"scheme": "world_blocks", "rotate": True},
                    "budget": {"max_usd_total": 1.0, "usd_per_decision_prior": 0.00056},
                    "recorder": {"observers": [], "spy_whispers": True}, "flashback": {"enabled": False},
                    "disk": {"min_free_gb": 1}}


class Step_local:  # a local-model step for the guard test
    kind, model, arm, k, name, variant = "stageB", "qwen36", "on", 3, "B-qwen36-K3-on", None


if __name__ == "__main__":
    test_replay()
    test_plan()
    test_variants()
    test_dry_run()
    test_arms()
    test_conditions()
    test_api()
    test_review_fixes()
    test_layout()
    test_no_embedding()
    test_haiku_fixes()
    test_campaign()
    test_cycle_kit()
    test_parallel_kit()
    test_relay()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}")
    sys.exit(1 if FAILS else 0)
