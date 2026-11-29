#!/usr/bin/env python3
"""Measure the API relay in finished world runs (DECISIONS.md "Decided 2026-11-28 (evening)": the 1-day test world is
the relay's first live use and must measure it). Local files only: no API calls, no key.

    python3 check_relay_run.py <world run dir | campaign dir> [...] [--out report.json]

Every folder under the given paths that holds a relay.jsonl is one world. For each world it matches the relay's
per-request records (relay.jsonl, api_relay.py) with the agents' llm_call records (mindcraft/*.jsonl) by request_id:
  - coverage: every successful agent call went through the relay, and every forwarded relay call belongs to an agent
    call (a forwarded call with no agent record is either one the agent stopped waiting for, client_gone, or one made
    without claude.js's purpose header, i.e. by agent-written code);
  - added delay: the agent's latency minus the relay's latency for the same request (single-attempt calls only);
  - tokens: the relay's usage counts against the agent's, per request and in total (they should be equal);
  - spend: both sides priced with api_models.json (the budget guard uses the larger);
  - statuses, refusals (by reason), purposes, upstream errors and retries.
The checks at the end print PASS / WARN / FAIL. A refusal or a call without a purpose is never expected in a real run.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import api_kit  # noqa: E402

TOKEN_PAIRS = (("input_tokens", "input_tokens"), ("cache_read_input_tokens", "cache_read_input_tokens"),
               ("cache_creation_input_tokens", "cache_creation_input_tokens"), ("output_tokens", "completion_tokens"))
OVERHEAD_WARN_S = 0.050


def _q(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    i = min(len(xs) - 1, max(0, round(q * (len(xs) - 1))))
    return xs[i]


def _read_relay(path: Path) -> tuple[dict | None, list[dict], dict | None]:
    start, reqs, stop = None, [], None
    with open(path, "rb") as fh:
        for raw in fh:
            if not raw.endswith(b"\n"):
                continue
            try:
                r = json.loads(raw)
            except ValueError:
                continue
            ev = r.get("event")
            if ev == "relay_start":
                start = r
            elif ev == "relay":
                reqs.append(r)
            elif ev == "relay_stop":
                stop = r
    return start, reqs, stop


def _last_record_times(world: Path) -> dict[str, float]:
    """The time of each agent's last log record (its process stopped writing then)."""
    out: dict[str, float] = {}
    for f in sorted((world / "mindcraft").glob("*.jsonl")):
        with open(f, "rb") as fh:
            for raw in fh:
                if not raw.endswith(b"\n"):
                    continue
                try:
                    e = json.loads(raw)
                except ValueError:
                    continue
                a, t = e.get("agent"), e.get("t_wall")
                if a and isinstance(t, (int, float)):
                    out[a] = max(out.get(a, 0.0), float(t))
    return out


def check_world(world: Path, api_models: dict) -> dict:
    start, reqs, stop = _read_relay(world / "relay.jsonl")
    calls = api_kit.read_llm_calls(world)
    meta = {}
    try:
        meta = json.loads((world / "run_meta.json").read_text())
    except (OSError, ValueError):
        pass
    ttl = api_kit.run_write_ttl(meta) if meta else "5m"

    by_id_relay: dict[str, list[dict]] = {}
    for r in reqs:
        if r.get("request_id"):
            by_id_relay.setdefault(r["request_id"], []).append(r)
    ok_calls = [c for c in calls if c.get("ok")]
    ok_with_id = [c for c in ok_calls if c.get("request_id")]
    matched = [(c, by_id_relay[c["request_id"]][-1]) for c in ok_with_id if c["request_id"] in by_id_relay]
    agent_ids = {c.get("request_id") for c in calls if c.get("request_id")}
    fwd_ok = [r for r in reqs if r.get("forwarded") and r.get("status") == 200]
    fwd_unmatched = [r for r in fwd_ok if r.get("request_id") not in agent_ids]
    last_t = _last_record_times(world)
    # answered after the agent's last record: in flight when the world stopped (the agent never got to log it)
    in_flight = [r for r in fwd_unmatched if not r.get("client_gone")
                 and r.get("t_wall", 0) > last_t.get(r.get("agent"), float("inf"))]
    rest = [r for r in fwd_unmatched if not r.get("client_gone") and r not in in_flight]
    # calls the agent itself aborted (a newer message replaced the turn): its llm_call has aborted=true and no
    # request_id, while the upstream call still finished and was billed. Matched per agent by count.
    aborted_left = Counter(c.get("agent") for c in calls if c.get("aborted") and not c.get("request_id"))
    aborted_matched, unexplained = [], []
    for r in rest:
        if aborted_left[r.get("agent")] > 0:
            aborted_left[r.get("agent")] -= 1
            aborted_matched.append(r)
        else:
            unexplained.append(r)

    overhead = [c["latency_s"] - r["latency_s"] for c, r in matched
                if c.get("attempts", 1) == 1 and isinstance(c.get("latency_s"), (int, float))
                and isinstance(r.get("latency_s"), (int, float))]
    token_mismatch = 0
    tot_relay = Counter()
    tot_agent = Counter()
    for c, r in matched:
        u = r.get("usage") or {}
        for rk, ck in TOKEN_PAIRS:
            tot_relay[rk] += int(u.get(rk) or 0)
            tot_agent[rk] += int(c.get(ck) or 0)
        if any(int(u.get(rk) or 0) != int(c.get(ck) or 0) for rk, ck in TOKEN_PAIRS):
            token_mismatch += 1

    usd = api_kit.run_usd(world, calls, api_models, ttl)
    upstream = (start or {}).get("upstream")
    rep = {
        "world": str(world),
        "upstream": upstream,
        "real_upstream": bool(upstream) and "mock" not in str(upstream),
        "model": (start or {}).get("model"),
        "agents": (start or {}).get("agents"),
        "relay_requests": len(reqs),
        "forwarded": sum(1 for r in reqs if r.get("forwarded")),
        "status": dict(Counter(str(r.get("status")) for r in reqs)),
        "refused": dict(Counter(r.get("refused") for r in reqs if r.get("refused"))),
        "purpose": dict(Counter(r.get("purpose") or "(none)" for r in reqs)),
        "upstream_error_types": dict(Counter(r.get("error_type") for r in reqs if r.get("error_type"))),
        "retries_seen": sum(1 for r in reqs if str(r.get("retry_count") or "0") not in ("0", "")),
        "client_gone": sum(1 for r in reqs if r.get("client_gone")),
        "agent_llm_calls": len(calls),
        "agent_ok_calls": len(ok_calls),
        "agent_ok_without_request_id": len(ok_calls) - len(ok_with_id),
        "agent_ok_matched_in_relay": len(matched),
        "relay_ok_without_agent_record": len(fwd_unmatched),
        "relay_ok_without_agent_record_client_gone": sum(1 for r in fwd_unmatched if r.get("client_gone")),
        "relay_ok_without_agent_record_in_flight_at_stop": len(in_flight),
        "relay_ok_without_agent_record_aborted_by_agent": len(aborted_matched),
        "relay_ok_without_agent_record_unexplained": len(unexplained),
        "relay_ok_without_agent_record_no_purpose": sum(1 for r in fwd_unmatched if not r.get("purpose")),
        "usd_matched": {"relay": api_kit.relay_usd([r for _, r in matched], api_models, ttl),
                        "agent": api_kit.summarize_calls([c for c, _ in matched], api_models, ttl)["usd_total"] if matched else 0.0},
        "added_delay_s": {"n": len(overhead), "median": _q(overhead, 0.5), "p95": _q(overhead, 0.95),
                          "max": max(overhead) if overhead else None},
        "upstream_latency_s": {"median": _q([r["latency_s"] for r in fwd_ok if isinstance(r.get("latency_s"), (int, float))], 0.5),
                               "p95": _q([r["latency_s"] for r in fwd_ok if isinstance(r.get("latency_s"), (int, float))], 0.95)},
        "agent_latency_s": {"median": _q([c["latency_s"] for c in ok_calls if isinstance(c.get("latency_s"), (int, float))], 0.5),
                            "p95": _q([c["latency_s"] for c in ok_calls if isinstance(c.get("latency_s"), (int, float))], 0.95)},
        "token_totals_matched": {"relay": dict(tot_relay), "agent": dict(tot_agent)},
        "token_mismatched_requests": token_mismatch,
        "usd": usd,
        "relay_stop_seen": stop is not None,
    }
    checks = []

    def chk(name: str, level: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "result": "PASS" if ok else level, "detail": detail})

    chk("relay used", "FAIL", len(reqs) > 0, f"{len(reqs)} relay requests")
    if rep["real_upstream"]:
        chk("real API reached through the relay (TLS)", "FAIL", rep["status"].get("200", 0) > 0,
            f"{rep['status'].get('200', 0)} answered 200 by {upstream}")
    chk("every successful agent call went through the relay", "FAIL",
        len(ok_calls) > 0 and len(matched) == len(ok_with_id) and rep["agent_ok_without_request_id"] == 0,
        f"{len(matched)}/{len(ok_calls)} matched by request_id")
    chk("no forwarded call outside the agents' own calls", "WARN", not unexplained,
        f"{rep['relay_ok_without_agent_record']} without an agent record: "
        f"{rep['relay_ok_without_agent_record_client_gone']} client_gone, {len(in_flight)} in flight at the stop, "
        f"{len(aborted_matched)} aborted by the agent (billed), "
        f"{len(unexplained)} unexplained ({rep['relay_ok_without_agent_record_no_purpose']} without a purpose)")
    chk("no refusals", "WARN", not rep["refused"], json.dumps(rep["refused"]))
    chk("no calls without claude.js's purpose", "WARN", "(none)" not in rep["purpose"], json.dumps(rep["purpose"]))
    chk("relay and agent token counts equal", "WARN", token_mismatch == 0 and tot_relay == tot_agent,
        f"{token_mismatch} requests differ")
    med = rep["added_delay_s"]["median"]
    chk(f"added delay median under {int(OVERHEAD_WARN_S * 1000)} ms", "WARN", med is not None and med < OVERHEAD_WARN_S,
        f"median {med if med is None else round(med * 1000, 1)} ms, p95 "
        f"{rep['added_delay_s']['p95'] if rep['added_delay_s']['p95'] is None else round(rep['added_delay_s']['p95'] * 1000, 1)} ms")
    um = rep["usd_matched"]
    chk("spend agrees on the same calls (within 1%)", "WARN",
        abs(um["relay"] - um["agent"]) <= 0.01 * max(um["relay"], um["agent"], 1e-9),
        f"relay ${um['relay']:.4f}, agents ${um['agent']:.4f}; whole run: relay ${(usd.get('usd_relay') or 0):.4f}, "
        f"agents ${usd['usd_llm_call']:.4f} (the budget guard counts the larger)")
    chk("relay stopped cleanly", "WARN", rep["relay_stop_seen"], "relay_stop record present" if stop else "no relay_stop")
    rep["checks"] = checks
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, help="write the full report as JSON here")
    a = ap.parse_args()
    worlds = []
    for p in a.paths:
        if (p / "relay.jsonl").exists():
            worlds.append(p)
        worlds += sorted(f.parent for f in p.rglob("relay.jsonl") if f.parent != p)
    if not worlds:
        print("no relay.jsonl under the given paths")
        return 2
    api_models = api_kit.load_api_models()
    reports, worst = [], "PASS"
    order = {"PASS": 0, "WARN": 1, "FAIL": 2}
    for w in worlds:
        r = check_world(w, api_models)
        reports.append(r)
        print(f"\n== {w}")
        print(f"   upstream {r['upstream']}; {r['relay_requests']} relay requests, {r['agent_ok_calls']} ok agent calls; "
              f"status {r['status']}; purposes {r['purpose']}")
        d, ul, al = r["added_delay_s"], r["upstream_latency_s"], r["agent_latency_s"]
        fmt = lambda v: "n/a" if v is None else f"{v * 1000:.1f} ms"  # noqa: E731
        print(f"   added delay median {fmt(d['median'])}, p95 {fmt(d['p95'])}, max {fmt(d['max'])} (n={d['n']}); "
              f"API latency at the relay median {ul['median']} s, p95 {ul['p95']} s; at the agent median {al['median']} s")
        print(f"   spend: relay ${(r['usd']['usd_relay'] or 0):.4f}, agents ${r['usd']['usd_llm_call']:.4f}")
        for c in r["checks"]:
            print(f"   {c['result']:<4} {c['check']}: {c['detail']}")
            if order[c["result"]] > order[worst]:
                worst = c["result"]
    print(f"\nrelay check: {worst} ({len(worlds)} world(s))")
    if a.out:
        a.out.write_text(json.dumps({"worlds": reports, "result": worst}, indent=1))
    return {"PASS": 0, "WARN": 0, "FAIL": 1}[worst]


if __name__ == "__main__":
    sys.exit(main())
