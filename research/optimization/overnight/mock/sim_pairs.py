#!/usr/bin/env python3
"""Deterministic check of the API plan's per-pair cost guard (review finding M1), with the real overnight.py main loop.

  python sim_pairs.py <scenario> <out_dir>        scenario: 1.7x | 1.8x

Only the trials are simulated: Kit.run() runs as in a real night (plan api, haiku55, K10 and K3, ON/OFF ABBA, the
bench's 5 + 30 min windows, --max-usd 15, the prior in api_models.json), but each API step writes a synthetic run
folder (run_meta.json + one llm_call record) instead of starting Paper and Mindcraft, and setup, preflight, process
cleanup and LM Studio calls are stubbed. A synthetic trial lasts exactly its planned agent time and costs a chosen
multiple of the prior rate, so the guard's numbers are exact:
  1.7x  the smoke trial (and every trial after it) costs 1.7x the prior. Spend + every remaining trial ($15.02) is over
        $15, which made the old rule skip all four trials; the K10 pair ($11.57 with the spend) fits, so it must run,
        and the K3 pair ($15.02) must be skipped.
  1.8x  the smoke trial costs the prior; the K10 trials cost 1.8x it. At B-haiku55-K10-off the old rule (spend +
        K10-off + the K3 pair = $15.84) skipped K10-off and left K10-on unpaired; the pair rule must run it ($12.20)
        and skip the K3 pair ($15.87).
For every decision the old rule's answer (spend + all remaining API steps > cap) is printed next to the new one.
The dollar figures above are at the cost prior of 2026-11-25 ($0.572 per agent-hour). Every cost here is linear in
the prior, so since the prior was set to the measured values (2026-11-27, about $0.18 per agent-hour) the cap is
scaled the same way (cap = $15 x current prior / that prior): the guard sees the same ratios and must make the same
decisions.
No network, no process other than this one (and caffeinate on macOS).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(KIT))
import overnight  # noqa: E402
import api_kit  # noqa: E402

FAILS: list[str] = []
# the cost_prior these scenarios were designed at (api_models.json before 2026-11-27); the cap scales with the prior
PRIOR_2026_11_25 = {"calls_per_agent_hour": 900, "input_tokens_per_call": 4700, "cache_read_share": 0.45,
                    "cache_write_tokens_per_call": 250, "output_tokens_per_call": 700}
CAP_AT_THAT_PRIOR = 15.0


def check(cond, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what, flush=True)
    if not cond:
        FAILS.append(what)


def namespace(out: Path) -> argparse.Namespace:
    return argparse.Namespace(
        plan="api", models="haiku55", ks="3,10", arms="on,off", off_fixes=False, off_fixes_switches=None,
        measure_min=30.0, warmup_min=5.0, sim_min=12, sim_warmup_min=3, latency_ks="1 10", latency_configs="A B C",
        latency_a_root=None, probe_rounds=3, cooldown_s=60, deadline=None, variants="", draft_model=None, only=None,
        settings_json=None, on_settings_json=None, tree=None, out=str(out), resume=None, label=None, mc_port=25999,
        mindserver_port=8999, server_src=None, clean_world=None, retries=1, skip_lms_check=True, run_tests=False,
        lms_bin="/usr/bin/false", mock=None, mock_anthropic=None, max_usd=15.0, guard_every_s=60, smoke_warmup_s=60,
        smoke_measure_s=120, smoke_retry_wait_s=0, cost_prior_usd_per_agent_hour=None, allow_battery=True, force=False,
        fail_step=None, dry_run=False, list_variants=False, verbose=False)


def main() -> int:
    scenario, out = sys.argv[1], Path(sys.argv[2]).resolve()
    if scenario not in ("1.7x", "1.8x"):
        sys.exit(__doc__)
    out.mkdir(parents=True, exist_ok=True)
    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-FAKE-sim-" + os.urandom(8).hex()  # never sent anywhere (no network)
    kit = overnight.Kit(namespace(out))
    prior_h = api_kit.prior_usd_per_agent_hour(kit.api, kit.api_ident("haiku55"))
    old_api = {**kit.api, "cost_prior": {**kit.api["cost_prior"], **PRIOR_2026_11_25}}
    old_h = api_kit.prior_usd_per_agent_hour(old_api, kit.api_ident("haiku55"))
    kit.max_usd = CAP_AT_THAT_PRIOR * prior_h / old_h
    spec = kit.api["models"]["haiku55"]

    def mult(step) -> float:
        if scenario == "1.7x":
            return 1.7
        return 1.0 if step.kind == "smoke" else 1.8

    def fake_trial(step):
        smoke = step.kind == "smoke"
        agent_s = step.k * (kit.window_s(smoke) + overnight.API_STOP_S)
        cost = mult(step) * prior_h / 3600 * agent_s
        root = out / "smoke" if smoke else out
        d = root / "stageB" / f"{step.model}_K{step.k}_{'smoke' if smoke else step.arm}"
        (d / "mindcraft").mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        span = kit.window_s(smoke) + overnight.API_STOP_S
        meta = {"plan": {"model": step.model, "k": step.k}, "status": "ok", "t_mindcraft_start": t0,
                "t_measure_start": t0 + 60, "t_measure_end": t0 + kit.window_s(smoke), "t_end": t0 + span,
                "config_snapshot": {"_kit": {"api": {"model": "claude-haiku-5-5"}, "arm": step.arm},
                                    "models": {"haiku55": spec}}}
        (d / "run_meta.json").write_text(json.dumps(meta))
        rec = {"event": "llm_call", "t_wall": t0 + 61, "ok": True, "model": "claude-haiku-5-5", "attempts": 1,
               "http_errors": [], "latency_s": 2.0, "input_tokens": 0, "cache_read_input_tokens": 0,
               "cache_creation_input_tokens": 0, "completion_tokens": round(cost / 0.50 * 1e6), "finish_reason": "end_turn"}
        (d / "mindcraft" / "agent_01.jsonl").write_text(json.dumps(rec) + "\n")
        return True, f"simulated: {api_kit.call_cost_usd(rec, api_kit.pricing_for('claude-haiku-5-5', kit.api)):.4f} USD"

    decisions = []
    orig_guard = kit.api_guard_before

    def guard(step, rest):
        ledger = kit.api_ledger()
        spent = sum(r["usd"] for r in ledger)
        later = [step] if step.kind == "smoke" else [s for s in [step, *rest] if kit.api_step(s)]
        old_need = sum(kit.project_usd(s, ledger) for s in later)
        why = orig_guard(step, rest)
        decisions.append({"step": step.name, "spent": spent, "old_rule_total": spent + old_need,
                          "old_rule": "skip" if spent + old_need > kit.max_usd else "run", "new_rule": "skip" if why else "run",
                          "why": why})
        return why

    kit.api_guard_before = guard
    kit.run_api_trial = fake_trial
    kit.freeze_tree = lambda: None
    kit.prepare_server = lambda: None
    kit.preflight = lambda: True
    kit.cleanup_processes = lambda why: None
    kit.unload_all = lambda: None
    kit.run_analysis = lambda: (True, "skipped in the simulation")
    overnight.sleep_events = lambda t0, t1, log_text=None: []
    rc = kit.run()

    print(f"\n== simulation {scenario} (cap ${kit.max_usd:.2f}, prior ${prior_h:.4f}/agent-h; exit {rc})")
    print(f"  {'step':<22}{'spent before':>13}{'old rule: spent+all':>21}{'old':>6}{'new':>6}")
    for d in decisions:
        print(f"  {d['step']:<22}{d['spent']:>13.2f}{d['old_rule_total']:>21.2f}{d['old_rule']:>6}{d['new_rule']:>6}")
    st = json.loads((out / "state.json").read_text())["steps"]
    status = {n: st.get(n, {}).get("status") for n in ("smoke-haiku55-K1-on", "B-haiku55-K10-on", "B-haiku55-K10-off",
                                                         "B-haiku55-K3-off", "B-haiku55-K3-on")}
    print("  status:", status)
    dec = {d["step"]: d for d in decisions}
    if scenario == "1.7x":
        check(dec["B-haiku55-K10-on"]["old_rule"] == "skip", "the old rule would have skipped every trial at B-haiku55-K10-on "
              f"(spend + all remaining ${dec['B-haiku55-K10-on']['old_rule_total']:.2f} > ${kit.max_usd:.2f})")
        check(status["B-haiku55-K10-on"] == "done" and status["B-haiku55-K10-off"] == "done",
              "the K10 pair fits under the cap and both trials ran")
        check(status["B-haiku55-K3-off"] == "skipped" and status["B-haiku55-K3-on"] == "skipped"
              and "pair skipped" in (st["B-haiku55-K3-off"].get("note") or ""),
              f"the K3 pair does not fit and was skipped whole ({st['B-haiku55-K3-off'].get('note')})")
    else:
        check(dec["B-haiku55-K10-off"]["old_rule"] == "skip", "the old rule would have skipped B-haiku55-K10-off and left "
              f"B-haiku55-K10-on unpaired (spend + all remaining ${dec['B-haiku55-K10-off']['old_rule_total']:.2f} > ${kit.max_usd:.2f})")
        check(status["B-haiku55-K10-on"] == "done" and status["B-haiku55-K10-off"] == "done",
              "the started K10 pair was completed (K10-off checked against its own cost)")
        check(status["B-haiku55-K3-off"] == "skipped" and status["B-haiku55-K3-on"] == "skipped",
              f"the K3 pair was dropped ({st['B-haiku55-K3-off'].get('note')})")
    import signal
    check(signal.getsignal(signal.SIGHUP) == kit._on_signal and signal.getsignal(signal.SIGTERM) == kit._on_signal,
          "SIGHUP handled like SIGTERM (clean wrap-up)")
    spent = json.loads((out / "state.json").read_text()).get("api", {}).get("spent_usd")
    check(spent is not None and spent <= kit.max_usd, f"spend ${spent} stays under the cap ${kit.max_usd:.2f}")
    print(f"== {scenario}: {'ALL OK' if not FAILS else f'{len(FAILS)} FAILED'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
