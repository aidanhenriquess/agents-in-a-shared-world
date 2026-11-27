"""Build results/summary.csv and results/summary.md from everything under results/raw/.

  python analysis/summarize.py

One row per run folder (stage, model, N/K, tick rate, repeat). Repeat runs are labelled _rep2, _rep3 ...;
the recommendation and hours-per-world use the mean over repeats. Only the measured window counts (warm-up excluded).
Stage B "decisions" = conversation-purpose LLM calls (the agent deciding what to say/do next). Memory-summary
and bot-responder calls are counted in total calls/hour but not as decisions.
"""
from __future__ import annotations

import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from benchlib import RAW, RESULTS, load_config  # noqa: E402

SKIP_LABELS = ("_smoke", "_capture")  # test runs, not part of the results
REP_RE = re.compile(r"_rep(\d+)")  # repeat runs of the same setup (--label rep2 ...)


def rep_of(r: dict) -> int:
    m = REP_RE.search(r["run_dir"])
    return int(m.group(1)) if m else 1


def skip(d: Path) -> bool:
    return any(s in d.name for s in SKIP_LABELS)

PARSE_ERR_RE = re.compile(r"^(Command is incorrectly formatted|.+ is not a command\.|Command \S+ was given \d+ args|"
                          r"Error: Param '|Invalid item type:)")
# heuristic: action output that signals the command did not achieve its goal (raw text is kept in the logs)
FAIL_RE = re.compile(r"!!Code threw exception!!|\bfail(ed|ure)?\b|could ?n[o']t|unable to|cannot|can't|don't have|do not have|"
                     r"not enough|no \w+ (nearby|found|within)|not found|too far|timed? ?out|invalid|requires an? (crafting[ _]table|furnace)", re.I)
PATH_RE = re.compile(r"stuck|no path|path ?find|couldn't reach|could not reach|unable to reach|cannot reach|took too long", re.I)

FIELDS = ["stage", "model", "agents", "tick_rate", "run", "run_dir", "measure_min", "decisions_per_agent_hour",
          "total_calls_per_hour", "p50_latency_s", "p95_latency_s", "p50_ttft_s", "p50_prompt_tokens",
          "p50_output_tokens", "peak_mem_used_gb", "peak_swap_gb", "swap_start_gb", "swap_growth_gb", "worst_pressure", "tps_mean", "tps_min",
          "mspt_med_mean", "parse_failure_rate", "command_failure_rate", "stuck_events", "discarded_replies", "discarded_reply_rate", "aborted_in_flight", "agent_restarts",
          "self_prompt_restarts", "llm_errors", "notes"]


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] if lo == hi else xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def rnd(x, d=2):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(x, d)


def sys_peaks(path: Path, t0: float, t1: float) -> dict:
    out = {"peak_mem_used_gb": None, "peak_swap_gb": None, "swap_start_gb": None, "swap_growth_gb": None, "worst_pressure": None}
    if not path.exists():
        return out
    rows = [r for r in csv.DictReader(open(path)) if t0 <= float(r["t_wall"]) <= t1]
    if not rows:
        return out
    f = lambda k: [float(r[k]) for r in rows if r.get(k) not in (None, "", "None")]
    out["peak_mem_used_gb"] = rnd(max(f("mem_used_gb"), default=None))
    sw = f("swap_used_gb")
    out["peak_swap_gb"] = rnd(max(sw, default=None))
    if sw:
        out["swap_start_gb"] = rnd(sw[0])
        out["swap_growth_gb"] = rnd(max(sw) - sw[0])
    lv = [int(float(r["pressure_level"])) for r in rows if r.get("pressure_level") not in (None, "", "None")]
    out["worst_pressure"] = {1: "normal", 2: "warning", 4: "critical"}.get(max(lv), str(max(lv))) if lv else None
    return out


def stage_a_rows() -> list[dict]:
    rows = []
    for d in sorted((RAW / "stageA").glob("*")):
        if skip(d) or not (d / "meta.json").exists() or not (d / "requests.jsonl").exists():
            continue
        meta = json.loads((d / "meta.json").read_text())
        t0, t1, n = meta["t_measure_start"], meta["t_measure_end"], meta["N"]
        reqs = [json.loads(x) for x in open(d / "requests.jsonl")]
        m = [r for r in reqs if r.get("ok") and r["phase"] == "measure" and r["t_end"] <= t1]
        errs = [r for r in reqs if not r.get("ok") and not r.get("in_flight_at_end") and t0 <= r["t_start"] <= t1]
        capped = [r for r in reqs if r.get("hit_context_limit") and r["t_start"] <= t1]
        cut = [r for r in reqs if r.get("in_flight_at_end")]
        notes = ["parse_failure = reply had no !command (approximation)"]
        if capped:
            notes.append(f"{len(capped)} replies hit the 16k context limit (runaway thinking)")
        if cut:
            notes.append(f"{len(cut)} requests still running when the window closed (longest {max(r['elapsed_s'] for r in cut):.0f}s)")
        hours = (t1 - t0) / 3600
        row = {"stage": "A", "model": meta["model"], "agents": n, "tick_rate": "", "run_dir": d.name,
               "measure_min": rnd((t1 - t0) / 60, 1),
               "decisions_per_agent_hour": rnd(len(m) / n / hours, 1),
               "total_calls_per_hour": rnd(len(m) / hours, 1),
               "p50_latency_s": rnd(pct([r["latency_s"] for r in m], .5)),
               "p95_latency_s": rnd(pct([r["latency_s"] for r in m], .95)),
               "p50_ttft_s": rnd(pct([r.get("ttft_s") for r in m], .5)),
               "p50_prompt_tokens": rnd(pct([r.get("prompt_tokens") for r in m], .5), 0),
               "p50_output_tokens": rnd(pct([r.get("output_tokens") for r in m], .5), 0),
               "parse_failure_rate": rnd(sum(1 for r in m if not r.get("has_command")) / len(m), 3) if m else None,
               "command_failure_rate": "", "stuck_events": "", "agent_restarts": "", "self_prompt_restarts": "",
               "tps_mean": "", "tps_min": "", "mspt_med_mean": "", "llm_errors": len(errs),
               "notes": "; ".join(notes)}
        row.update(sys_peaks(d / "sys_stats.csv", t0, t1))
        rows.append(row)
    return rows


def load_events(log_dir: Path) -> list[dict]:
    ev = []
    for f in log_dir.glob("*.jsonl"):
        for line in open(f):
            try:
                ev.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    ev.sort(key=lambda e: e.get("t_wall", 0))
    return ev


def stage_b_rows() -> list[dict]:
    rows = []
    for d in sorted((RAW / "stageB").glob("*")):
        mp = d / "run_meta.json"
        if skip(d) or not mp.exists():
            continue
        meta = json.loads(mp.read_text())
        if "t_measure_start" not in meta:
            continue
        plan = meta["plan"]
        k = plan["k"]
        t0 = meta["t_measure_start"]
        t1 = min(meta["t_measure_end"], meta.get("t_stop_begin", meta["t_measure_end"]))
        if t1 <= t0:
            continue
        hours = (t1 - t0) / 3600
        ev = [e for e in load_events(d / "mindcraft") if t0 <= e.get("t_wall", 0) <= t1]
        calls = [e for e in ev if e["event"] == "llm_call"]
        ok_calls = [e for e in calls if e.get("ok")]
        # abort patch: a request cancelled because a newer message made its reply useless (not an LLM error)
        aborted = [e for e in calls if e.get("aborted")]
        convo = [e for e in ok_calls if e.get("purpose") == "conversation"]
        decisions = [e for e in ev if e["event"] == "decision"]
        results = [e for e in ev if e["event"] == "command_result"]
        # promptConvo returns '' (an "empty" decision) when a newer message arrived while the reply was being
        # generated (Mindcraft discards it) or retries ran out. That is wasted LLM work, not a parse failure.
        # A model that really answered with no text shows up as a conversation llm_call with response_chars == 0.
        model_empty = sum(1 for e in convo if (e.get("response_chars") or 0) == 0)
        disc_ev = [e for e in ev if e["event"] == "response_discarded"]
        if disc_ev:  # patch logs discards explicitly
            discarded = sum(1 for e in disc_ev if e.get("when") in ("after_generation", "retries_exhausted", "aborted_in_flight"))
        else:  # older logs (or no discards): an empty decision right after that agent's non-empty conversation reply
            discarded, last = 0, {}
            for e in ev:
                if e["event"] == "llm_call" and e.get("purpose") == "conversation":
                    last[e["agent"]] = e
                elif e["event"] == "decision":
                    prev = last.pop(e["agent"], None)
                    if e.get("empty") and prev is not None and (prev.get("response_chars") or 0) > 0:
                        discarded += 1
        used = [e for e in decisions if not e.get("empty")]
        parse_fail = model_empty + sum(1 for e in used if e.get("command_exists") is False
                                       or (e.get("source") == "self" and not e.get("command")))
        parse_fail += sum(1 for e in results if e.get("result") and PARSE_ERR_RE.match(e["result"]))
        parse_den = len(used) + model_empty
        acts = [e for e in ev if e["event"] == "action_end" and e.get("source") == "command"]
        act_fail = sum(1 for e in acts if not e.get("success") or e.get("timedout") or FAIL_RE.search(e.get("output") or ""))
        stuck = sum(1 for e in ev if e["event"] == "mode_activation" and e.get("mode") == "unstuck")
        stuck += sum(1 for e in acts if PATH_RE.search(e.get("output") or ""))
        stuck += sum(1 for e in ev if e["event"] == "clean_kill" and "stuck" in (e.get("msg") or "").lower())
        restarts = sum(1 for e in ev if e["event"] == "agent_process_restart")
        sp_restarts = sum(1 for e in ev if e["event"] == "self_prompt_restart")
        active_agents = {e["agent"] for e in convo}
        notes = []
        if meta.get("status") not in (None, "ok"):
            notes.append(f"status: {meta.get('status')}")
        if len(active_agents) < k:
            notes.append(f"only {len(active_agents)}/{k} agents made decisions")
        lim = [e for e in ok_calls if e.get("finish_reason") == "length"]
        if lim:
            notes.append(f"{len(lim)} calls hit the 16k context limit (runaway thinking)")
        row = {"stage": "B" if plan.get("tick_rate", 20) == 20 else "C", "model": plan["model"], "agents": k,
               "tick_rate": plan.get("tick_rate", 20), "run_dir": d.name, "measure_min": rnd((t1 - t0) / 60, 1),
               "decisions_per_agent_hour": rnd(len(used) / k / hours, 1),  # replies the agent acted on
               "total_calls_per_hour": rnd(len(ok_calls) / hours, 1),
               "p50_latency_s": rnd(pct([e["latency_s"] for e in ok_calls], .5)),
               "p95_latency_s": rnd(pct([e["latency_s"] for e in ok_calls], .95)),
               "p50_ttft_s": "", "p50_prompt_tokens": rnd(pct([e.get("prompt_tokens") for e in convo], .5), 0),
               "p50_output_tokens": rnd(pct([e.get("completion_tokens") for e in convo], .5), 0),
               "parse_failure_rate": rnd(parse_fail / parse_den, 3) if parse_den else None,
               "discarded_replies": discarded,
               "discarded_reply_rate": rnd(discarded / (len(convo) + len(aborted)), 3) if convo else None,
               "aborted_in_flight": len(aborted),
               "command_failure_rate": rnd(act_fail / len(acts), 3) if acts else None,
               "stuck_events": stuck, "agent_restarts": restarts, "self_prompt_restarts": sp_restarts,
               "llm_errors": len(calls) - len(ok_calls) - len(aborted), "notes": "; ".join(notes)}
        row.update(sys_peaks(d / "sys_stats.csv", t0, t1))
        tp = d / "server_tps.csv"
        if tp.exists():
            tr = [r for r in csv.DictReader(open(tp)) if t0 <= float(r["t_wall"]) <= t1]
            tps = [float(r["tps_5s"]) for r in tr if r.get("tps_5s") not in (None, "")] or \
                  [float(r["tps_1m"]) for r in tr if r.get("tps_1m") not in (None, "")]
            ms = [float(r["mspt_med_10s"]) for r in tr if r.get("mspt_med_10s") not in (None, "")] or \
                 [float(r["mspt_avg_5s"]) for r in tr if r.get("mspt_avg_5s") not in (None, "")]
            row.update({"tps_mean": rnd(statistics.mean(tps)) if tps else None, "tps_min": rnd(min(tps)) if tps else None,
                        "mspt_med_mean": rnd(statistics.mean(ms)) if ms else None})
        rows.append(row)
    return rows


def flags(r: dict, tg: dict) -> list[str]:
    out = []
    if r.get("swap_growth_gb") is not None and r["swap_growth_gb"] > tg["max_swap_growth_gb"]:
        out.append(f"swap grew {r['swap_growth_gb']} GB during the run")
    if r.get("swap_start_gb") is not None and r["swap_start_gb"] > tg.get("max_swap_at_start_gb", 1.0):
        out.append(f"run started with {r['swap_start_gb']} GB swap already used (restart the Mac before runs)")
    if r.get("worst_pressure") in ("warning", "critical"):
        out.append(f"memory pressure {r['worst_pressure']}")
    tr = float(r["tick_rate"]) if r.get("tick_rate") not in ("", None) else 20.0
    if r.get("tps_mean") not in ("", None) and r["tps_mean"] < tg["min_mean_tps"] * tr / 20:
        out.append(f"TPS mean {r['tps_mean']} (target {tr:g})")
    if r.get("agent_restarts"):
        out.append(f"{r['agent_restarts']} agent restarts")
    if r.get("llm_errors"):
        out.append(f"{r['llm_errors']} LLM errors")
    if r.get("discarded_reply_rate") not in ("", None) and r["discarded_reply_rate"] > 0.10:
        out.append(f"{r['discarded_reply_rate']:.0%} of LLM replies discarded (newer message arrived mid-generation)")
    if r.get("parse_failure_rate") not in ("", None) and r["parse_failure_rate"] > 0.25:
        out.append(f"parse failures {r['parse_failure_rate']:.0%}")
    if r.get("notes"):
        out.append(r["notes"])
    return out


def b_by_k(rows: list[dict], model: str) -> dict:
    """Stage B (normal tick rate) for one model: K -> mean over repeat runs."""
    out = {}
    for r in rows:
        if r["stage"] == "B" and r["model"] == model:
            out.setdefault(r["agents"], []).append(r)
    agg = {}
    for k, rs in sorted(out.items()):
        dphs = [r.get("decisions_per_agent_hour") or 0 for r in sorted(rs, key=rep_of)]
        tps = [r["tps_mean"] for r in rs if r.get("tps_mean") not in ("", None)]
        agg[k] = {"agents": k, "n_runs": len(rs), "dphs": dphs, "dph": rnd(statistics.mean(dphs), 1),
                  "swap_growth": max((r.get("swap_growth_gb") or 0) for r in rs), "tps_mean": min(tps) if tps else None}
    return agg


def main() -> None:
    cfg = load_config()
    tg = cfg["targets"]
    rows = stage_a_rows() + stage_b_rows()
    for r in rows:
        r["run"] = rep_of(r)
    order = lambda r: (r["stage"], r["model"], float(r["tick_rate"] or 20), r["agents"], r["run"])
    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in sorted(rows, key=order):
            w.writerow({k: r.get(k) for k in FIELDS})

    L = ["# Capacity benchmark summary", "",
         f"Targets: ≥ {tg['min_decisions_per_agent_hour']} decisions/agent/hour, swap growth during the run ≤ {tg['max_swap_growth_gb']} GB, "
         f"mean TPS ≥ {tg['min_mean_tps']}. Hours/world assumes {tg['decisions_per_agent_per_world']} decisions per agent.", "",
         "| stage | model | agents | tick | run | dec/agent/h | calls/h | p50 lat s | p95 lat s | p50 TTFT s | p50 in tok | p50 out tok | peak mem GB | swap GB (growth) | pressure | TPS mean/min | parse fail | cmd fail | hours/world |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=order):
        dph = r.get("decisions_per_agent_hour") or 0
        hpw = rnd(tg["decisions_per_agent_per_world"] / dph, 1) if dph else None
        tps = f"{r.get('tps_mean')}/{r.get('tps_min')}" if r.get("tps_mean") not in ("", None) else ""
        L.append(f"| {r['stage']} | {r['model']} | {r['agents']} | {r.get('tick_rate') or ''} | {r['run']} | {r.get('decisions_per_agent_hour')} | "
                 f"{r.get('total_calls_per_hour')} | {r.get('p50_latency_s')} | {r.get('p95_latency_s')} | {r.get('p50_ttft_s') or ''} | "
                 f"{r.get('p50_prompt_tokens')} | {r.get('p50_output_tokens')} | {r.get('peak_mem_used_gb')} | {r.get('peak_swap_gb')} (+{r.get('swap_growth_gb')}) | "
                 f"{r.get('worst_pressure')} | {tps} | {r.get('parse_failure_rate')} | {r.get('command_failure_rate') or ''} | {hpw} |")

    def runs_note(a: dict) -> str:
        return f", mean of {a['n_runs']} runs: " + " / ".join(f"{x:g}" for x in a["dphs"]) if a["n_runs"] > 1 else ""

    L += ["", "## Recommended max agents per world (Stage B, normal tick rate)", ""]
    for model in sorted({r["model"] for r in rows}):
        agg = b_by_k(rows, model)
        ok = [a for a in agg.values() if a["dph"] >= tg["min_decisions_per_agent_hour"]
              and a["swap_growth"] <= tg["max_swap_growth_gb"]
              and (a["tps_mean"] is None or a["tps_mean"] >= tg["min_mean_tps"])]
        if not agg:
            L.append(f"- **{model}**: no Stage B runs yet.")
        elif not ok:
            best = max(agg.values(), key=lambda a: a["dph"])
            L.append(f"- **{model}**: no tested K ({', '.join(map(str, agg))}) meets all targets. Best was K={best['agents']} at "
                     f"{best['dph']} decisions/agent/h{runs_note(best)}. Consider fewer agents or a faster setup.")
        else:
            best = max(ok, key=lambda a: a["agents"])
            dph = best["dph"]
            L.append(f"- **{model}**: K = **{best['agents']}** ({dph} decisions/agent/h{runs_note(best)} → "
                     f"~{tg['decisions_per_agent_per_world'] / dph:.1f} h per world at {tg['decisions_per_agent_per_world']} decisions/agent).")

    L += ["", f"## Hours needed for one world (Stage B, normal tick rate, {tg['decisions_per_agent_per_world']} decisions per agent)", ""]
    for model in sorted({r["model"] for r in rows if r["stage"] == "B"}):
        parts = [f"K={a['agents']}: {tg['decisions_per_agent_per_world'] / a['dph']:.1f} h ({a['dph']:g}/agent/h{runs_note(a)})"
                 for a in b_by_k(rows, model).values() if a["dph"]]
        L.append(f"- **{model}**: " + "; ".join(parts))

    L += ["", "## Anything that broke or looked off (auto-flagged)", ""]
    any_flag = False
    for r in rows:
        fl = flags(r, tg)
        if fl:
            any_flag = True
            L.append(f"- {r['stage']} {r['model']} {r['agents']} agents (tick {r.get('tick_rate') or '-'}): " + "; ".join(fl))
    a_rows = [r for r in rows if r["stage"] == "A"]
    for model in sorted({r["model"] for r in a_rows}):
        mr = {r["agents"]: r for r in a_rows if r["model"] == model}
        if 1 in mr and mr[1].get("total_calls_per_hour"):
            for n, r in mr.items():
                # serialized serving keeps total calls/h flat as N grows; batching raises it
                if n >= 3 and r.get("total_calls_per_hour") is not None and \
                        r["total_calls_per_hour"] / mr[1]["total_calls_per_hour"] < 1.25:
                    any_flag = True
                    L.append(f"- Stage A {model}: total calls/h at N={n} is only "
                             f"{r['total_calls_per_hour'] / mr[1]['total_calls_per_hour']:.2f}× N=1 — "
                             "requests look serialized (check `lms ps` PARALLEL / lms load --parallel).")
    if not any_flag:
        L.append("- nothing auto-flagged (still read the console logs and watch one run live).")
    L += ["", "_Generated by analysis/summarize.py. Failure/stuck counts use heuristics on raw action output; "
          "raw text is in results/raw/stageB/*/mindcraft/*.jsonl._"]
    (RESULTS / "summary.md").write_text("\n".join(L) + "\n")
    print(f"wrote {RESULTS / 'summary.csv'} and {RESULTS / 'summary.md'} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
