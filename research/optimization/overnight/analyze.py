#!/usr/bin/env python3
"""One comparison table: tonight's live trials (extended_commands ON vs OFF) against BENCH/results/summary.md.

Arms come from each run's kit_step.json (on, off, off_fixes = old setup + fixes); a run without one is on/off by its
settings_json. Each run's condition_id (run_meta.json, common/conditions.py) is listed with it.

  python analyze.py <night_out_dir> [<more night dirs> ...] [--md OUT.md] [--csv OUT.csv]

Live-trial metrics are computed by the bench's own analysis/summarize.py (stage_b_rows, imported unchanged and
pointed at <night>/stageB instead of results/raw/stageB), so every column means exactly what it means in
summary.md. The past rows are read from BENCH/results/summary.csv (Stage B, tick 20), averaged over repeat runs.
Extra columns, computed the same way for both arms tonight:
  parse fail+    summary.md's parse-failure count plus parse texts its PARSE_ERR_RE misses: "Invalid block type" and
                 "Invalid block or item type" (old parser, both arms) and the first flag-on wording "Could not read the
                 arguments of !x" (later reworded to start with "Command is incorrectly formatted", which PARSE_ERR_RE
                 already counts). Never smaller than parse fail.
  conv p50 s     latency of conversation (decision) calls only; summary.md's p50/p95 mix in memory summaries
  stuck/agent/h, restarts/agent/h   summary.md counts normalized by agents and measured hours
Latency-script results (sim_agents.mjs, A/B/C at 1 and 10 agents) are summarized with latency_scripts/summarize_sim.py.
Anthropic API runs (api_models.json, e.g. haiku55) get one more table, per trial, from their llm_call records
(src/models/claude.js) at the prices in api_models.json (api_kit.py): $ for the whole run (warm-up included; what was
billed) and for the measured window, $ per agent-hour (measured window), the cache-read share of input tokens
(cache read / (uncached input + cache read + cache write)), refusals, HTTP errors by status (429, 529, other 5xx,
other 4xx; every failed attempt, SDK retries included), retries (attempts - 1), failed calls, and p50/p95 request
latency (successful calls, SDK retries included; the same definition as summary.md's p50/p95 lat). The smoke trial
and set-aside attempts are listed too, and the night's total API spend. A trial is flagged THROTTLED when more than 5%
of its HTTP attempts got a 429 or it needed more than 0.25 SDK retries per call (api_kit.THROTTLE_*; both numbers are
shown): its latency and decision rate then measure the account's rate limit, so its rows in the live-trial table are
marked and its comparison is not a clean result. The kit's rate-limit check after the smoke trial (projected demand at
each K vs the anthropic-ratelimit-* limits) and its per-pair cost-guard decisions are listed from state.json.
API models that differ only in claude.js params.prompt_layout (api_models.json haiku55 / haiku55_cache: the
cache-friendly layout of research/optimization/cache-layout.md) get one more table, "Prompt layout": per K and arm,
$ per agent-hour, $ and tokens per conversation call (uncached input, cache read, cache write, output), the cache-read
share and the behaviour columns, with the Δ of the state_after_history layout against the default one.
"""
from __future__ import annotations

import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent.parent.parent
LAT = HERE.parent / "latency_scripts"
sys.path.insert(0, str(BENCH / "common"))
sys.path.insert(0, str(BENCH / "analysis"))
sys.path.insert(0, str(LAT))
import summarize as S  # noqa: E402  BENCH/analysis/summarize.py (read-only use)
import run_health  # noqa: E402
from benchlib import load_config  # noqa: E402
sys.path.insert(0, str(HERE))
import api_kit  # noqa: E402  (this kit: Anthropic API prices and llm_call cost)

NEW_PARSE_RE = re.compile(r"^(Could not read the arguments of !|Invalid block type:|Invalid block or item type:)")
NUM_FIELDS = ["decisions_per_agent_hour", "total_calls_per_hour", "p50_latency_s", "p95_latency_s", "p50_prompt_tokens",
              "p50_output_tokens", "parse_failure_rate", "command_failure_rate", "stuck_events", "agent_restarts",
              "discarded_reply_rate", "tps_mean", "peak_mem_used_gb", "swap_growth_gb", "measure_min"]
COLS = [("dec/agent/h", "decisions_per_agent_hour", "pct"), ("calls/h", "total_calls_per_hour", "pct"),
        ("p50 lat s", "p50_latency_s", "pct"), ("p95 lat s", "p95_latency_s", "pct"), ("conv p50 s", "conv_p50_s", "pct"),
        ("p50 in tok", "p50_prompt_tokens", "pct"), ("p50 out tok", "p50_output_tokens", "pct"),
        ("parse fail", "parse_failure_rate", "abs"), ("parse fail+", "parse_failure_rate_ext", "abs"),
        ("cmd fail", "command_failure_rate", "abs"), ("stuck/agent/h", "stuck_per_agent_h", "pct"),
        ("restarts/agent/h", "restarts_per_agent_h", "pct"), ("discarded", "discarded_reply_rate", "abs"),
        ("TPS mean", "tps_mean", "abs"), ("peak mem GB", "peak_mem_used_gb", "abs"), ("swap growth GB", "swap_growth_gb", "abs"),
        ("hours/world", "hours_per_world", "pct")]


def f(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def mean(xs):
    xs = [x for x in (f(v) for v in xs) if x is not None]
    return statistics.mean(xs) if xs else None


def per_agent_h(count, agents, minutes):
    c, a, m = f(count), f(agents), f(minutes)
    return c / a / (m / 60) if c is not None and a and m else None


def extra_metrics(run_dir: Path) -> dict:
    """Same window and decision definitions as summarize.stage_b_rows, plus flag-on-only counters."""
    meta = json.loads((run_dir / "run_meta.json").read_text())
    t0 = meta["t_measure_start"]
    t1 = min(meta["t_measure_end"], meta.get("t_stop_begin", meta["t_measure_end"]))
    ev = [e for e in S.load_events(run_dir / "mindcraft") if t0 <= e.get("t_wall", 0) <= t1]
    calls = [e for e in ev if e["event"] == "llm_call"]
    ok = [e for e in calls if e.get("ok")]
    convo = [e for e in ok if e.get("purpose") == "conversation"]
    decisions = [e for e in ev if e["event"] == "decision"]
    used = [e for e in decisions if not e.get("empty")]
    results = [e for e in ev if e["event"] == "command_result"]
    model_empty = sum(1 for e in convo if (e.get("response_chars") or 0) == 0)
    base = model_empty + sum(1 for e in used if e.get("command_exists") is False or (e.get("source") == "self" and not e.get("command")))
    base += sum(1 for e in results if e.get("result") and S.PARSE_ERR_RE.match(e["result"]))
    new = sum(1 for e in results if e.get("result") and not S.PARSE_ERR_RE.match(e["result"]) and NEW_PARSE_RE.match(e["result"]))
    den = len(used) + model_empty
    cnt = lambda name: sum(1 for e in ev if e["event"] == name)
    return {
        "decisions": len(used), "parse_failure_rate_ext": round((base + new) / den, 3) if den else None,
        "new_parse_texts": new, "unknown_command_decisions": sum(1 for e in used if e.get("command_exists") is False),
        "conv_p50_s": S.rnd(S.pct([e["latency_s"] for e in convo], .5)),
        "memory_summaries": sum(1 for e in ok if e.get("purpose") == "memory_summary"),
        "self_prompt_kept": cnt("self_prompt_kept"), "decision_waited_for_mode": cnt("decision_waited_for_mode"),
        "llm_output_cap": cnt("llm_output_cap"), "memory_summary_failed": cnt("memory_summary_failed"),
        "docs_retrieved": cnt("docs_retrieved"), "init_message_skipped": cnt("init_message_skipped"),
    }


def tonight_rows(night: Path) -> list[dict]:
    if not (night / "stageB").exists():
        return []
    S.RAW = night  # stage_b_rows() reads RAW / "stageB"; only this module attribute is changed, in memory
    rows = S.stage_b_rows()
    state = json.loads((night / "state.json").read_text()) if (night / "state.json").exists() else {}
    for r in rows:
        d = night / "stageB" / r["run_dir"]
        meta = json.loads((d / "run_meta.json").read_text())
        kit = json.loads((d / "kit_step.json").read_text()) if (d / "kit_step.json").exists() else {}
        sj = meta.get("settings_json") or {}
        r["night"] = night.name
        r["arm"] = kit.get("arm") or ("on" if sj.get("extended_commands") is True else "off")
        r["condition_id"] = meta.get("condition_id") or ""
        r["code_id"] = meta.get("code_id") or ""
        r["variant"] = kit.get("variant") or ""
        r["mock"] = bool((meta.get("config_snapshot") or {}).get("_kit", {}).get("mock") or state.get("mock"))
        r["health_rc"], r["health"] = run_health.check(d)
        r.update(extra_metrics(d))
        r["stuck_per_agent_h"] = per_agent_h(r.get("stuck_events"), r["agents"], r.get("measure_min"))
        r["restarts_per_agent_h"] = per_agent_h(r.get("agent_restarts"), r["agents"], r.get("measure_min"))
        dph = f(r.get("decisions_per_agent_hour"))
        r["hours_per_world"] = round(500 / dph, 1) if dph else None
        a = api_metrics(d, meta)
        if a:
            r.update({k: v for k, v in a.items() if k not in r})
    return rows


API_FIELDS = ["api_usd_run", "api_usd_measured", "api_usd_per_agent_h", "api_cache_read_share", "api_refusals",
              "api_http_429", "api_http_529", "api_http_5xx", "api_http_4xx", "api_retries", "api_429_share",
              "api_retries_per_call", "api_throttled", "api_failed_calls",
              "api_aborted_calls", "api_ok_calls", "api_p50_request_latency_s", "api_p95_request_latency_s",
              "api_input_tokens", "api_cache_read_tokens", "api_cache_write_tokens", "api_output_tokens",
              "api_prompt_layout", "api_conv_input", "api_conv_cache_read", "api_conv_cache_write", "api_conv_output",
              "api_conv_usd_per_call"]
LAYOUT_COLS = [("$/agent-h", "api_usd_per_agent_h", "pct"), ("$/conv call", "api_conv_usd_per_call", "pct"),
               ("uncached in/call", "api_conv_input", "pct"), ("cache read/call", "api_conv_cache_read", "pct"),
               ("cache write/call", "api_conv_cache_write", "pct"), ("out/call", "api_conv_output", "pct"),
               ("cache-read share", "api_cache_read_share", "abs"), ("dec/agent/h", "decisions_per_agent_hour", "pct"),
               ("conv p50 s", "conv_p50_s", "pct"), ("parse fail", "parse_failure_rate", "abs"),
               ("cmd fail", "command_failure_rate", "abs"), ("discarded", "discarded_reply_rate", "abs")]


LAYOUT_FMT = {"api_usd_per_agent_h": "{:.4f}", "api_conv_usd_per_call": "{:.6f}", "api_conv_input": "{:.0f}",
              "api_conv_cache_read": "{:.0f}", "api_conv_cache_write": "{:.0f}", "api_conv_output": "{:.0f}"}


def layout_fmt(key: str, v, kind: str) -> str:
    x = f(v)
    return LAYOUT_FMT[key].format(x) if key in LAYOUT_FMT and x is not None else fmt(v, kind)


def layout_section(good: list[dict]) -> list[str]:
    """API trials that differ only in params.prompt_layout: per (identifier, other params, K, arm), each layout's mean
    and the Δ of every non-default layout against the default one. [] when there is no such pair."""
    groups: dict = {}
    for r in good:
        if r.get("api_prompt_layout") is None:
            continue
        key = (r.get("api_identifier"), r.get("api_params_other"), r["agents"], r["arm"], r.get("variant") or "")
        groups.setdefault(key, {}).setdefault(r["api_prompt_layout"], []).append(r)
    rows = []
    for (ident, other, k, arm, var), by in sorted(groups.items(), key=lambda x: (str(x[0][0]), str(x[0][1]), -x[0][2], x[0][3])):
        if api_kit.DEFAULT_LAYOUT not in by or len(by) < 2:
            continue
        A = {lay: {c[1]: mean(r.get(c[1]) for r in rs) for c in LAYOUT_COLS} for lay, rs in by.items()}
        for lay in sorted(by, key=lambda x: (x != api_kit.DEFAULT_LAYOUT, x)):
            rs = by[lay]
            names = ", ".join(sorted({r["model"] for r in rs}))
            label = f"{lay} ({names})" + (" **[THROTTLED]**" if any(r.get("api_throttled") for r in rs) else "")
            rows.append(f"| {ident} {other} | {k} | {arm} | {label} | {len(rs)} | "
                        + " | ".join(layout_fmt(c[1], A[lay][c[1]], c[2]) for c in LAYOUT_COLS) + " |")
        for lay in sorted(x for x in by if x != api_kit.DEFAULT_LAYOUT):
            rows.append(f"| {ident} {other} | {k} | {arm} | **Δ {lay} vs default** | | "
                        + " | ".join(delta(A[lay], A[api_kit.DEFAULT_LAYOUT], c[1], c[2]) for c in LAYOUT_COLS) + " |")
    if not rows:
        return []
    return ["", "## Prompt layout (Anthropic API): state_after_history vs default", "",
            "Trials of the same model and params apart from claude.js params.prompt_layout (api_models.json haiku55 vs "
            "haiku55_cache; research/optimization/cache-layout.md). Measured window; per-call columns are means over "
            "successful conversation calls (memory summaries are the same in both layouts). Δ: percentages for $, tokens, "
            "decision rate and latency; absolute differences for shares and rates.", "",
            "| model, params | K | arm | layout (model keys) | runs | " + " | ".join(c[0] for c in LAYOUT_COLS) + " |",
            "|" + "---|" * (len(LAYOUT_COLS) + 5)] + rows


def api_metrics(d: Path, meta: dict | None = None, api_models: dict | None = None) -> dict | None:
    """Anthropic API cost and health of one run folder (None for a local-model run). The metrics use the measured
    window, like every other column (the whole run when there is none); $ for the whole run is what was billed
    (warm-up and shutdown included)."""
    if meta is None:
        try:
            meta = json.loads((d / "run_meta.json").read_text())
        except (OSError, ValueError):
            meta = {}
    calls = api_kit.read_llm_calls(d)
    if not api_kit.is_api_run(meta, calls):
        return None
    api_models = api_models or api_kit.load_api_models()
    ttl = api_kit.run_write_ttl(meta)
    whole = api_kit.summarize_calls(calls, api_models, ttl)
    t0, te = meta.get("t_measure_start"), meta.get("t_measure_end")
    t1 = min(te, meta.get("t_stop_begin") or te) if te else None
    k = (meta.get("plan") or {}).get("k")
    win = api_kit.summarize_calls(calls, api_models, ttl, t0, t1) if t0 is not None and t1 is not None and t1 > t0 else None
    use = win or whole
    if win and k:
        per_h = win["usd_total"] / k / ((t1 - t0) / 3600)
    else:  # no measured window (smoke stopped early, set-aside attempt): agent time since Mindcraft started
        ts, tend = meta.get("t_mindcraft_start"), meta.get("t_end")
        per_h = (whole["usd_total"] / k / ((tend - ts) / 3600)
                 if k and ts is not None and tend is not None and tend > ts else None)
    share, rpc, throttled = api_kit.throttle_numbers(use)
    cfg = meta.get("config_snapshot") or {}
    spec = (cfg.get("models") or {}).get((meta.get("plan") or {}).get("model")) or {}
    params = dict(spec.get("params") or {})
    params.pop("prompt_layout", None)
    w0, w1 = (t0, t1) if win else (None, None)
    conv = api_kit.call_token_means(calls, w0, w1, "conversation")
    conv_usd = None
    price = api_kit.pricing_for(spec.get("identifier"), api_models)
    if conv and price:
        conv_usd = api_kit.call_cost_usd({"ok": True, "input_tokens": conv["input"], "cache_read_input_tokens": conv["cache_read"],
                                          "cache_creation_input_tokens": conv["cache_write"], "completion_tokens": conv["output"]},
                                         price, ttl)
    layout = {"api_prompt_layout": api_kit.run_prompt_layout(meta), "api_identifier": spec.get("identifier"),
              "api_params_other": json.dumps(params, sort_keys=True),
              "api_conv_calls": conv["calls"] if conv else None,
              "api_conv_input": round(conv["input"]) if conv else None,
              "api_conv_cache_read": round(conv["cache_read"]) if conv else None,
              "api_conv_cache_write": round(conv["cache_write"]) if conv else None,
              "api_conv_output": round(conv["output"]) if conv else None,
              "api_conv_usd_per_call": round(conv_usd, 6) if conv_usd is not None else None}
    return {**layout, "api_429_share": round(share, 3) if share is not None else None,
            "api_retries_per_call": round(rpc, 3) if rpc is not None else None, "api_throttled": throttled,
            "api_usd_run": round(whole["usd_total"], 4), "api_usd_measured": round(win["usd_total"], 4) if win else None,
            "api_usd_per_agent_h": round(per_h, 3) if per_h is not None else None,
            "api_cache_read_share": use["cache_read_share"], "api_refusals": use["refusals"],
            "api_http_429": use["http_429"], "api_http_529": use["http_529"], "api_http_5xx": use["http_5xx"],
            "api_http_4xx": use["http_4xx"], "api_retries": use["retries"], "api_failed_calls": use["failed"],
            "api_aborted_calls": use["aborted"], "api_ok_calls": use["ok"],
            "api_p50_request_latency_s": S.rnd(use["p50_latency_s"]), "api_p95_request_latency_s": S.rnd(use["p95_latency_s"]),
            "api_input_tokens": use["tokens"]["input"], "api_cache_read_tokens": use["tokens"]["cache_read"],
            "api_cache_write_tokens": use["tokens"]["cache_write"], "api_output_tokens": use["tokens"]["output"],
            "api_window": "measured" if win else "whole run", "api_unpriced_calls": whole["unpriced_calls"],
            "api_mock": bool(((meta.get("config_snapshot") or {}).get("_kit") or {}).get("mock"))}


def api_extra_runs(night: Path) -> list[dict]:
    """API runs outside the live-trial table: the smoke trial and set-aside attempts (their spend counts too)."""
    out = []
    for group, pat in (("smoke", "smoke/stageB/*"), ("set aside", "_set_aside/*")):
        for d in sorted(night.glob(pat)):
            if not (d / "mindcraft").is_dir():
                continue
            a = api_metrics(d)
            if a:
                kit = json.loads((d / "kit_step.json").read_text()) if (d / "kit_step.json").exists() else {}
                out.append({"night": night.name, "run_dir": d.name, "group": group, "arm": kit.get("arm") or "",
                            "health": kit.get("api_health") or "", **a})
    return out


def past_setup(run_dir: str, raw_b: Path) -> str:
    """'old' when a past run used the old setup with nothing of the new one (no extended_commands true and, when the
    run recorded them, no sub-setting on), else 'new' or 'old+switches'. Since 2026-11-25 bench.config.json runs the
    new setup (QUESTIONS.md Q1), so results/summary.csv can hold both; only 'old' runs are the past baseline here."""
    p = raw_b / run_dir / "run_meta.json"
    try:
        meta = json.loads(p.read_text())
    except (OSError, ValueError):
        return "old"  # no record: every run before 2026-11-25 was the old setup
    if (meta.get("settings_json") or {}).get("extended_commands") is True:
        return "new"
    subs = (meta.get("effective_settings") or {}).get("sub_settings") or {}
    return "old+switches" if any(v is True for k, v in subs.items() if k != "extended_commands") else "old"


def past_rows(csv_path: Path, raw_b: Path | None = None, left_out: list | None = None) -> list[dict]:
    raw_b = raw_b or BENCH / "results" / "raw" / "stageB"
    rows = []
    for r in csv.DictReader(open(csv_path)):
        if r["stage"] != "B" or f(r["tick_rate"]) not in (None, 20.0):
            continue
        setup = past_setup(r.get("run_dir") or "", raw_b)
        if setup != "old":
            if left_out is not None:
                left_out.append(f"{r.get('run_dir')} ({setup})")
            continue
        r["agents"] = int(r["agents"])
        r["stuck_per_agent_h"] = per_agent_h(r.get("stuck_events"), r["agents"], r.get("measure_min"))
        r["restarts_per_agent_h"] = per_agent_h(r.get("agent_restarts"), r["agents"], r.get("measure_min"))
        dph = f(r.get("decisions_per_agent_hour"))
        r["hours_per_world"] = round(500 / dph, 1) if dph else None
        rows.append(r)
    return rows


def agg(rows: list[dict]) -> dict:
    keys = {c[1] for c in COLS} | {"decisions"}
    out = {k: mean(r.get(k) for r in rows) for k in keys}
    out["n"] = len(rows)
    out["dphs"] = [f(r.get("decisions_per_agent_hour")) for r in rows]
    dph = out.get("decisions_per_agent_hour")
    out["hours_per_world"] = round(500 / dph, 1) if dph else None
    return out


def fmt(v, kind="abs") -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 1 and v != 0 and kind == "abs" else f"{v:.1f}" if abs(v) < 1000 else f"{v:.0f}"
    return str(v)


def delta(a: dict, b: dict, key: str, kind: str) -> str:
    x, y = f(a.get(key)), f(b.get(key))
    if x is None or y is None:
        return ""
    if kind == "pct":
        return f"{(x - y) / y * 100:+.0f}%" if y else ""
    return f"{x - y:+.3f}" if abs(x - y) < 1 else f"{x - y:+.1f}"


def sim_rows(night: Path) -> list[dict]:
    import summarize_sim as SS  # latency_scripts/summarize_sim.py
    rows = []
    for d in sorted((night / "latency").glob("*/sim*_k*")) + sorted((night / "latency").glob("*/simvar_*")):
        if d.is_dir() and (d / "run_meta.json").exists():
            try:
                r = SS.summarize(str(d))
            except Exception as e:  # noqa: BLE001
                r = {"run": d.name, "error": str(e)}
            m = re.match(r"sim_(\w+?)_([ABC])_k(\d+)$", d.name)
            r["model"] = d.parent.name
            r["config"] = m.group(2) if m else d.name.replace("simvar_", "C+").replace("_k10", "")
            rows.append(r)
    return rows


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None
    for k in ("--md", "--csv", "--baseline-csv"):
        if opt(k) in args:
            args.remove(opt(k))
    if not args:
        sys.exit(__doc__)
    nights = [Path(a).resolve() for a in args]
    md_path = Path(opt("--md") or nights[0] / "comparison.md")
    csv_path = Path(opt("--csv") or nights[0] / "comparison.csv")
    base_csv = Path(opt("--baseline-csv") or BENCH / "results" / "summary.csv")
    cfg = load_config()
    tg = cfg["targets"]

    tonight = [r for n in nights for r in tonight_rows(n)]
    past_left_out: list[str] = []  # past runs that are not the old setup (bench runs since 2026-11-25, Q1)
    past = past_rows(base_csv, base_csv.parent / "raw" / "stageB", past_left_out) if base_csv.exists() else []
    states = {n.name: (json.loads((n / "state.json").read_text()) if (n / "state.json").exists() else {}) for n in nights}
    mock = any(r.get("mock") for r in tonight) or any(s.get("mock") for s in states.values())
    api_extra = [r for n in nights for r in api_extra_runs(n)]
    api_tonight = [r for r in tonight if r.get("api_usd_run") is not None]

    L = ["# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md", ""]
    if mock:
        llm = ("mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs" if (api_tonight or api_extra)
               else "mock/mock_lmstudio.mjs")
        L += [f"> **MOCK RUN: the LLM was {llm}. These numbers validate the kit only; they are not "
              "measurements of Qwen, Andy or Claude.**", ""]
    L += [f"Nights: {', '.join(n.name for n in nights)}. Live-trial metrics: BENCH/analysis/summarize.py definitions "
          f"(measured window only, warm-up excluded). Past = {base_csv.relative_to(BENCH) if base_csv.is_relative_to(BENCH) else base_csv} "
          "(old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded "
          "the whole time are in the table (run_health.py); others are listed below."
          + (f" Past runs left out because they are not the old setup: {', '.join(past_left_out)}." if past_left_out else ""),
          f"Targets: >= {tg['min_decisions_per_agent_hour']} decisions/agent/h, swap growth <= {tg['max_swap_growth_gb']} GB, "
          f"mean TPS >= {tg['min_mean_tps']}. Hours/world = 500 decisions per agent / dec/agent/h.", ""]
    hdr = "| model | K | condition | runs | " + " | ".join(c[0] for c in COLS) + " |"
    L += ["## Live trials (one table)", "", hdr, "|" + "---|" * (len(COLS) + 4)]
    good = [r for r in tonight if r["health_rc"] == 0]
    combos = sorted({(r["model"], r["agents"]) for r in good} | {(r["model"], r["agents"]) for r in past
                     if (r["model"], r["agents"]) in {(t["model"], t["agents"]) for t in tonight}},
                    key=lambda x: (x[0], x[1]))
    if not tonight:
        combos = sorted({(r["model"], r["agents"]) for r in past if r["agents"] in (3, 10)})
    verdict = []
    for model, k in combos:
        p = [r for r in past if r["model"] == model and r["agents"] == k]
        off = [r for r in good if r["model"] == model and r["agents"] == k and r["arm"] == "off" and not r["variant"]]
        on = [r for r in good if r["model"] == model and r["agents"] == k and r["arm"] == "on" and not r["variant"]]
        offx = [r for r in good if r["model"] == model and r["agents"] == k and r["arm"] == "off_fixes" and not r["variant"]]
        groups = [("past: summary.md", p), ("tonight OFF (baseline)", off), ("tonight OFF+fixes (old setup + fixes)", offx),
                  ("tonight ON (optimized)", on)]
        for v in sorted({r["variant"] for r in good if r["variant"] and r["model"] == model and r["agents"] == k}):
            groups.append((f"ON + variant {v}", [r for r in good if r["model"] == model and r["agents"] == k and r["variant"] == v]))
        A = {name: agg(rs) for name, rs in groups if rs}
        for name, rs in groups:
            if not rs:
                continue
            a = A[name]
            runs = f"{a['n']}" + (f" ({' / '.join(fmt(x) for x in a['dphs'])})" if a["n"] > 1 else "")
            label = name + (" **[THROTTLED]**" if any(r.get("api_throttled") for r in rs) else "")
            L.append(f"| {model} | {k} | {label} | {runs} | " + " | ".join(fmt(a.get(c[1]), c[2]) for c in COLS) + " |")
        on_a, off_a, p_a = A.get("tonight ON (optimized)"), A.get("tonight OFF (baseline)"), A.get("past: summary.md")
        offx_a = A.get("tonight OFF+fixes (old setup + fixes)")
        if on_a and off_a:
            L.append(f"| {model} | {k} | **Δ ON vs OFF** | | " + " | ".join(delta(on_a, off_a, c[1], c[2]) for c in COLS) + " |")
        if on_a and offx_a:
            L.append(f"| {model} | {k} | **Δ ON vs OFF+fixes** | | " + " | ".join(delta(on_a, offx_a, c[1], c[2]) for c in COLS) + " |")
        if offx_a and off_a:
            L.append(f"| {model} | {k} | Δ OFF+fixes vs OFF | | " + " | ".join(delta(offx_a, off_a, c[1], c[2]) for c in COLS) + " |")
        if offx_a and p_a:
            L.append(f"| {model} | {k} | Δ OFF+fixes vs past | | " + " | ".join(delta(offx_a, p_a, c[1], c[2]) for c in COLS) + " |")
        if on_a and p_a:
            L.append(f"| {model} | {k} | Δ ON vs past | | " + " | ".join(delta(on_a, p_a, c[1], c[2]) for c in COLS) + " |")
        if off_a and p_a:
            L.append(f"| {model} | {k} | Δ OFF vs past (drift check) | | " + " | ".join(delta(off_a, p_a, c[1], c[2]) for c in COLS) + " |")
        for name in ("tonight ON (optimized)", "tonight OFF (baseline)", "tonight OFF+fixes (old setup + fixes)"):
            a = A.get(name)
            if a and a.get("decisions_per_agent_hour") is not None:
                meets = a["decisions_per_agent_hour"] >= tg["min_decisions_per_agent_hour"] \
                    and (a.get("swap_growth_gb") or 0) <= tg["max_swap_growth_gb"] \
                    and (a.get("tps_mean") is None or a["tps_mean"] >= tg["min_mean_tps"])
                thr = any(r.get("api_throttled") for _, rs in groups if _ == name for r in rs)
                verdict.append(f"- {model} K={k} {name}: {fmt(a['decisions_per_agent_hour'])} dec/agent/h -> "
                               f"{'meets' if meets else 'does not meet'} all targets"
                               + (" (THROTTLED by the API rate limit: not a clean result)" if thr else ""))
    L += ["", "Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences "
          "for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.", ""]
    thr = [r for r in good if r.get("api_throttled")]
    if thr:
        L += [f"**THROTTLED trials** (more than {api_kit.THROTTLE_429_SHARE:.0%} of HTTP attempts got a 429, or more than "
              f"{api_kit.THROTTLE_RETRIES_PER_CALL} SDK retries per call): "
              + ", ".join(f"{r['run_dir']} (429 share {fmt(r.get('api_429_share'))}, retries/call "
                          f"{fmt(r.get('api_retries_per_call'))})" for r in thr)
              + ". Their latency and decision rates measure the account's rate limit, not the setup; a Δ involving "
              "them is not a clean comparison.", ""]
    if verdict:
        L += ["## Targets", ""] + verdict + [""]

    L += ["## Every live run tonight", "",
          "| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | "
          "summaries | loop kept | waited for mode | output cap | notes |", "|" + "---|" * 16]
    for r in sorted(tonight, key=lambda r: (r["night"], r["run_dir"])):
        L.append(f"| {r['night']} | {r['run_dir']} | {r['arm']} | {r.get('condition_id', '')} | {r['variant']} | {'ok' if r['health_rc'] == 0 else r['health']} | "
                 f"{r.get('measure_min')} | {r.get('decisions')} | {r.get('decisions_per_agent_hour')} | {r.get('unknown_command_decisions')} | "
                 f"{r.get('new_parse_texts')} | {r.get('memory_summaries')} | {r.get('self_prompt_kept')} | {r.get('decision_waited_for_mode')} | "
                 f"{r.get('llm_output_cap')} | {'; '.join(S.flags(r, tg))[:300]} |")
    for n in nights:
        sa = sorted((n / "_set_aside").glob("*")) if (n / "_set_aside").exists() else []
        if sa:
            L += ["", f"Set aside in {n.name} (failed or interrupted attempts, kept for inspection): "
                  + ", ".join(x.name for x in sa)]

    if api_tonight or api_extra:
        cols = [("layout", "api_prompt_layout"), ("$ run", "api_usd_run"), ("$ measured", "api_usd_measured"), ("$/agent-h", "api_usd_per_agent_h"),
                ("cache-read share", "api_cache_read_share"), ("refusals", "api_refusals"), ("429", "api_http_429"),
                ("529", "api_http_529"), ("5xx", "api_http_5xx"), ("other 4xx", "api_http_4xx"),
                ("retries", "api_retries"), ("429 share", "api_429_share"), ("retries/call", "api_retries_per_call"),
                ("throttled", "api_throttled"), ("failed calls", "api_failed_calls"), ("ok calls", "api_ok_calls"),
                ("p50 req s", "api_p50_request_latency_s"), ("p95 req s", "api_p95_request_latency_s")]
        total = sum(r["api_usd_run"] for r in api_tonight + api_extra)
        L += ["", "## Anthropic API per trial (cost, cache, refusals, errors)", "",
              "Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; "
              "cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole "
              "run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); "
              "every other column is the run's measured window (the whole run when it has none, e.g. an interrupted "
              "attempt). HTTP errors count every failed attempt, SDK retries included.", "",
              "| night | run | kind | arm | " + " | ".join(c[0] for c in cols) + " |", "|" + "---|" * (len(cols) + 4)]
        for r in sorted(api_tonight, key=lambda r: (r["night"], r["run_dir"])):
            L.append(f"| {r['night']} | {r['run_dir']} | trial | {r['arm']} | " + " | ".join(fmt(r.get(c[1])) for c in cols) + " |")
        for r in api_extra:
            L.append(f"| {r['night']} | {r['run_dir']} | {r['group']} | {r['arm']} | " + " | ".join(fmt(r.get(c[1])) for c in cols) + " |")
        L += ["", f"API spend in these nights (every run above, smoke and set-aside attempts included): **${total:.2f}**"
              + (" (fake API: no money was spent)" if mock else "")]
        L += ["", f"Throttled = 429 share of HTTP attempts > {api_kit.THROTTLE_429_SHARE:.0%} or retries per call > "
              f"{api_kit.THROTTLE_RETRIES_PER_CALL}."]
        for name, st in states.items():
            api = st.get("api") or {}
            if api.get("halt"):
                L.append(f"- {name}: API steps stopped early: {api['halt']}")
            for pair, dec in (api.get("pairs") or {}).items():
                L.append(f"- {name}: pair {pair}: {dec}")
            for model, rl in (api.get("rate_limits") or {}).items():
                if not rl.get("limits_per_min"):
                    L.append(f"- {name}: rate limits ({model}): no anthropic-ratelimit-* headers in the smoke trial; not checked")
                    continue
                lim = ", ".join(f"{k.replace('_', ' ')} {v:,}/min" for k, v in rl["limits_per_min"].items())
                L.append(f"- {name}: rate limits ({model}) from the smoke trial's headers: {lim}")
                for pr in rl.get("projections") or []:
                    parts = "; ".join(f"{n.replace('_', ' ')} {r['demand_per_min']:,} ({r['share']:.0%})"
                                      for n, r in pr["limits"].items())
                    loud = {"ok": "", "warn": " **!!! WARNING: over 80% of a limit, expect 429s**",
                            "skip": " **!!! over 150% of a limit: pair skipped**"}[pr["decision"]]
                    L.append(f"  - projected demand at K={pr['k']}: {parts}{loud}")

    L += layout_section(good)

    sims = [r for n in nights for r in sim_rows(n)]
    if sims:
        cols = ["model", "config", "agents", "dec_per_agent_h", "dec_p50", "dec_p95", "conv_p50", "conv_p95", "conv_in_tok_p50",
                "conv_out_tok_p50", "summ_calls", "summ_out_share", "aborted", "errors", "length_finish", "embed_p50",
                "blocked_n", "blocked_s", "inflight_mean"]
        L += ["", "## Latency scripts (sim_agents.mjs: real Prompter/History/LM Studio client, synthetic game state)", "",
              "A = flag off (baseline), B = Tier 1 snapshot (flag on, before optimization), C = optimized tree (flag on); "
              "C+<name> = config C with an optional request variant. Absolute numbers differ from live trials; compare A/B/C.", "",
              "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for r in sorted(sims, key=lambda r: (r["model"], r.get("agents") or 0, r["config"])):
            L.append("| " + " | ".join(fmt(r.get(c)) for c in cols) + " |")
        probes = sorted(p for n in nights for p in list((n / "latency").glob("*/probe_*.txt")) + list((n / "variants").glob("*/probe.txt")))
        if probes:
            L += ["", "Prefix probes (TTFT cold / repeat / append / stats change; see the files): "
                  + ", ".join(str(p.relative_to(p.parents[2])) for p in probes)]

    L += ["", "## Night log", ""]
    for name, st in states.items():
        steps = st.get("steps", {})
        L.append(f"- **{name}**: " + ", ".join(f"{k}={v.get('status')}" for k, v in steps.items()))
        if st.get("flag_off_docs_identical") is not None:
            L.append(f"  - flag-off command/skill docs identical to the pre-Tier-1 baseline: {st['flag_off_docs_identical']}")
        if st.get("off_arm_pure_baseline") is not None:
            L.append(f"  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): "
                     f"{st['off_arm_pure_baseline']}")
        for arm, rec in (st.get("arms") or {}).items():
            subs = sorted(k for k, v in (rec.get("sub_settings") or {}).items() if v is True)
            L.append(f"  - arm {arm}: sub-settings on: {', '.join(subs) or 'none'}")
        if st.get("key_scans"):
            leak = st.get("key_leak")
            L.append(f"  - API key scans of the output folder: {len(st['key_scans'])}; "
                     + (f"**the key was found** ({leak.get('when')}): {', '.join(leak.get('files', [])[:10])}" if leak
                        else "the key was in no file"))
        if (st.get("api") or {}).get("spent_usd") is not None:
            L.append(f"  - API spend recorded by the kit: ${st['api']['spent_usd']:.2f} of --max-usd "
                     f"${st['api'].get('max_usd', 0):.2f}")
        for w in st.get("warnings", [])[:20]:
            L.append(f"  - warning: {w}")
        if st.get("failed_steps"):
            L.append(f"  - failed steps (after retry): {', '.join(st['failed_steps'])}")
    L += ["", "_Generated by research/optimization/overnight/analyze.py._"]
    md_path.write_text("\n".join(L) + "\n")

    fields = ["night", "run_dir", "model", "agents", "arm", "condition_id", "code_id", "variant", "health_rc", "decisions", "measure_min"] + \
             [c[1] for c in COLS] + ["unknown_command_decisions", "new_parse_texts", "memory_summaries", "self_prompt_kept",
                                     "decision_waited_for_mode", "llm_output_cap", "notes"] + API_FIELDS
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in tonight:
            w.writerow(r)
        for r in past:
            if r["agents"] in {t["agents"] for t in tonight} or not tonight:
                w.writerow({**r, "night": "past_summary_csv", "arm": "off(old)"})
    print(f"wrote {md_path} and {csv_path} ({len(tonight)} live runs, {len(sims)} sim runs, {len(past)} past rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
